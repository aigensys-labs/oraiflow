"""OCCF-governed execution adapters for registered read-only capabilities."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from services.agent_runtime.execution_errors import MCPToolExecutionError
from services.agent_runtime.observability import current_trace_id
from services.agent_runtime.interpretation import (
    strip_assessment_tool_arguments,
    with_required_interpretation_assessment,
)
from shared.data_policy import redact_for_model
from shared.policy_decisions import emit_agent_policy_decision, reason_code as policy_reason_code
from shared.contracts.registry import (
    ContractViolation,
    capability_by_name,
    create_result_envelope,
    get_capability,
    parse_result_envelope,
    pydantic_model_for_schema,
    validate_capability_input,
)

logger = logging.getLogger("oraiflow.agent_runtime.capabilities")


def _provider_retry_category(error_code: Any) -> Any:
    """Normalize connector timeout/transport aliases to OCCF retry categories."""
    return {
        "MCP_TIMEOUT": "TIMEOUT",
        "TIMEOUT": "TIMEOUT",
        "MCP_TRANSPORT_UNAVAILABLE": "TRANSPORT_UNAVAILABLE",
        "TRANSPORT_UNAVAILABLE": "TRANSPORT_UNAVAILABLE",
    }.get(error_code, error_code)


async def execute_read_capability(
    tool_name: str,
    arguments: dict[str, Any] | None = None,
    *,
    connector=None,
    trace_id_provider=current_trace_id,
    capability_lookup=capability_by_name,
) -> str:
    """Execute one registered MCP read under its declared contract and retry policy."""
    if connector is None:
        # Import the network client only at the execution edge. The OCCF
        # validation/retry owner remains importable without the MCP SDK.
        from services.agent_runtime.mcp_client import call_banking_tool

        connector = call_banking_tool
    registered = capability_lookup(tool_name, kind="mcp")
    if not registered:
        raise ValueError(f"Unregistered MCP capability: {tool_name}")
    capability_id, contract = registered
    # Runtime-created planned calls carry a validated semantic assessment next
    # to the OCCF arguments. The StructuredTool adapter used to strip these
    # transport fields, but planner-owned reads bypass that adapter and arrive
    # here directly. Enforce the same boundary centrally so every dispatch
    # path sends only the registered capability's input fields to OCCF/MCP.
    raw_arguments = arguments if isinstance(arguments, dict) else {}
    stripped_fields = [
        str(key)
        for key in raw_arguments
        if key == "interpretation_assessment" or str(key).startswith("orai_")
    ]
    payload = strip_assessment_tool_arguments(raw_arguments)
    if stripped_fields:
        logger.debug(
            "capability_internal_metadata_stripped trace_id=%s capability=%s fields=%s",
            trace_id_provider(),
            capability_id,
            ",".join(sorted(stripped_fields)),
        )
    trace_id = trace_id_provider()
    try:
        validate_capability_input(capability_id, payload)
    except ContractViolation:
        expected_fields = set((contract.get("input_schema") or {}).get("properties", {}).keys())
        unexpected_fields = sorted(set(payload) - expected_fields)
        logger.warning(
            "capability_input_rejected trace_id=%s capability=%s "
            "reason=SCHEMA_VALIDATION supplied_fields=%s unexpected_fields=%s",
            trace_id,
            capability_id,
            ",".join(sorted(payload)),
            ",".join(unexpected_fields),
        )
        await asyncio.to_thread(
            emit_agent_policy_decision,
            decision_point="occf.capability_input_validation",
            policy_id="occf.capability_input_contract",
            requested_action=capability_id,
            outcome="DENIED",
            reason_code="INVALID_INPUT_SCHEMA",
            trace_id=trace_id if trace_id != "-" else None,
        )
        envelope = create_result_envelope(
            capability_id,
            "INVALID_INPUT",
            error={"code": "INVALID_INPUT", "retryable": False},
            trace_id=trace_id,
        )
        return json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))

    execution = contract.get("execution", {})
    retry = execution.get("retry", {})
    max_attempts = max(1, int(retry.get("max_attempts", 1)))
    retry_enabled = (
        retry.get("strategy") == "bounded_exponential" and execution.get("idempotent") is True
    )
    if not retry_enabled:
        max_attempts = 1
    timeout_seconds = max(0.1, int(execution.get("timeout_ms", 10000)) / 1000)
    backoff_ms = retry.get("backoff_ms", [])
    retry_on = set(retry.get("retry_on", []))
    last_error_type = "MCP_UNAVAILABLE"
    started_at = time.perf_counter()

    for attempt in range(1, max_attempts + 1):
        try:
            raw = await asyncio.wait_for(connector(tool_name, payload), timeout=timeout_seconds)
        except MCPToolExecutionError:
            # MCP was reachable and the requested tool ran far enough to
            # return an application-level error. This is not transport
            # unavailability and is never eligible for transport retries.
            last_error_type = "MCP_TOOL_EXECUTION_FAILED"
            logger.warning(
                "mcp_tool_execution_failed trace_id=%s capability=%s",
                trace_id,
                capability_id,
            )
            await asyncio.to_thread(
                emit_agent_policy_decision,
                decision_point="occf.capability_execution",
                policy_id="occf.capability_execution_policy",
                requested_action=capability_id,
                outcome="ERROR",
                reason_code="MCP_TOOL_EXECUTION_FAILED",
                trace_id=trace_id if trace_id != "-" else None,
            )
            envelope = create_result_envelope(
                capability_id,
                "REJECTED",
                error={"code": last_error_type, "retryable": False},
                trace_id=trace_id,
            )
            break
        except Exception as exc:
            timed_out = isinstance(exc, asyncio.TimeoutError)
            last_error_type = "MCP_TIMEOUT" if timed_out else "MCP_TRANSPORT_UNAVAILABLE"
            retry_category = "TIMEOUT" if timed_out else "TRANSPORT_UNAVAILABLE"
            if retry_enabled and retry_category in retry_on and attempt < max_attempts:
                delay_ms = backoff_ms[min(attempt - 1, len(backoff_ms) - 1)] if backoff_ms else 0
                logger.warning(
                    "capability_retry trace_id=%s capability=%s attempt=%d reason=%s delay_ms=%d",
                    trace_id,
                    capability_id,
                    attempt,
                    last_error_type,
                    int(delay_ms),
                )
                if delay_ms:
                    await asyncio.sleep(int(delay_ms) / 1000)
                continue
            await asyncio.to_thread(
                emit_agent_policy_decision,
                decision_point="occf.capability_execution",
                policy_id="occf.capability_execution_policy",
                requested_action=capability_id,
                outcome="ERROR",
                reason_code=policy_reason_code(last_error_type, "MCP_UNAVAILABLE"),
                trace_id=trace_id if trace_id != "-" else None,
            )
            envelope = create_result_envelope(
                capability_id,
                "UNAVAILABLE",
                error={"code": last_error_type, "retryable": True},
                trace_id=trace_id,
            )
            break

        try:
            provider_envelope = parse_result_envelope(capability_id, raw)
        except ContractViolation as exc:
            # Keep envelope-shape failures distinct from structurally valid
            # envelopes whose capability payload violates the registered output
            # schema. Both are rejected, but the diagnostic must identify the
            # connector response as the source of invalid data.
            error_code = (
                "INVALID_CONNECTOR_RESPONSE"
                if exc.section == "output"
                else "INVALID_CONNECTOR_ENVELOPE"
            )
            logger.warning(
                "capability_output_rejected trace_id=%s capability=%s reason=%s",
                trace_id,
                capability_id,
                error_code,
            )
            await asyncio.to_thread(
                emit_agent_policy_decision,
                decision_point="occf.connector_output_validation",
                policy_id="occf.connector_output_contract",
                requested_action=capability_id,
                outcome="DENIED",
                reason_code=error_code,
                trace_id=trace_id if trace_id != "-" else None,
            )
            envelope = create_result_envelope(
                capability_id,
                "INVALID_RESPONSE",
                error={"code": error_code, "retryable": False},
                trace_id=trace_id,
            )
            break
        except (TypeError, ValueError):
            logger.warning(
                "capability_output_rejected trace_id=%s capability=%s "
                "reason=INVALID_CONNECTOR_ENVELOPE",
                trace_id,
                capability_id,
            )
            await asyncio.to_thread(
                emit_agent_policy_decision,
                decision_point="occf.connector_output_validation",
                policy_id="occf.connector_output_contract",
                requested_action=capability_id,
                outcome="DENIED",
                reason_code="INVALID_CONNECTOR_ENVELOPE",
                trace_id=trace_id if trace_id != "-" else None,
            )
            envelope = create_result_envelope(
                capability_id,
                "INVALID_RESPONSE",
                error={"code": "INVALID_CONNECTOR_ENVELOPE", "retryable": False},
                trace_id=trace_id,
            )
            break

        provider_outcome = provider_envelope["outcome"]
        provider_error = provider_envelope.get("error") or {}
        if (
            provider_outcome == "UNAVAILABLE"
            and provider_error.get("retryable") is True
            and retry_enabled
            and _provider_retry_category(provider_error.get("code")) in retry_on
            and attempt < max_attempts
        ):
            delay_ms = backoff_ms[min(attempt - 1, len(backoff_ms) - 1)] if backoff_ms else 0
            logger.warning(
                "capability_retry trace_id=%s capability=%s attempt=%d "
                "reason=PROVIDER_UNAVAILABLE delay_ms=%d",
                trace_id,
                capability_id,
                attempt,
                int(delay_ms),
            )
            if delay_ms:
                await asyncio.sleep(int(delay_ms) / 1000)
            continue

        if provider_outcome in {"SUCCESS", "EMPTY", "PARTIAL"}:
            await asyncio.to_thread(
                emit_agent_policy_decision,
                decision_point="occf.capability_execution",
                policy_id="occf.capability_execution_policy",
                requested_action=capability_id,
                outcome="ALLOWED",
                reason_code={
                    "SUCCESS": "READ_COMPLETED",
                    "EMPTY": "READ_COMPLETED_EMPTY",
                    "PARTIAL": "READ_COMPLETED_PARTIAL",
                }[provider_outcome],
                trace_id=trace_id if trace_id != "-" else None,
            )
            evidence = dict(provider_envelope["evidence"])
            evidence["provider_trace_id"] = provider_envelope["trace_id"]
            evidence["trace_id"] = trace_id
            envelope = create_result_envelope(
                capability_id,
                provider_outcome,
                data=provider_envelope["data"],
                evidence=evidence,
                trace_id=trace_id,
            )
        else:
            await asyncio.to_thread(
                emit_agent_policy_decision,
                decision_point="occf.capability_result",
                policy_id="occf.capability_result_policy",
                requested_action=capability_id,
                outcome=("ERROR" if provider_outcome == "UNAVAILABLE" else "DENIED"),
                reason_code=policy_reason_code(
                    provider_error.get("code") or f"PROVIDER_{provider_outcome}",
                    "PROVIDER_RESULT_REJECTED",
                ),
                trace_id=trace_id if trace_id != "-" else None,
            )
            envelope = create_result_envelope(
                capability_id,
                provider_outcome,
                error=provider_error,
                trace_id=trace_id,
            )
        break

    logger.info(
        "capability_execution_finished trace_id=%s capability=%s kind=mcp "
        "duration_ms=%d attempts=%d outcome=%s",
        trace_id,
        capability_id,
        round((time.perf_counter() - started_at) * 1000),
        attempt,
        envelope["outcome"],
    )
    return redact_for_model(json.dumps(envelope, ensure_ascii=False, separators=(",", ":")))


def build_mcp_agent_tool(capability_id: str, read_executor) -> Any:
    """Build the internal ToolNode adapter and OCCF validation boundary.

    The interpretation model is not given executable MCP tools. Runtime-created
    calls pass through this adapter only after the task planner has selected
    and validated the capability from OCCF.
    """
    from langchain_core.tools import StructuredTool

    contract = get_capability(capability_id)
    if (
        contract.get("kind") != "mcp"
        or contract.get("authorization", {}).get("agent_invocable") is not True
        or contract.get("execution", {}).get("effect") not in {"read", "read_only"}
    ):
        raise RuntimeError(
            "Capability is not an agent-invocable read-only MCP tool: " f"{capability_id}"
        )
    base_args_model = pydantic_model_for_schema(
        contract["input_schema"],
        "".join(part.title() for part in contract["name"].split("_")) + "Input",
    )
    # Keep the OCCF wire schema unchanged. This adapter carries the validated
    # task assessment through the established final security gate; it is not
    # exposed to the model as an executable tool.
    args_model = with_required_interpretation_assessment(
        base_args_model,
        "".join(part.title() for part in contract["name"].split("_")) + "AssessedInput",
    )

    async def invoke(**arguments):
        # ToolNode may materialize optional model-facing assessment defaults;
        # none of those fields belong on the OCCF wire contract.
        contract_arguments = strip_assessment_tool_arguments(arguments)
        return await read_executor(contract["name"], contract_arguments)

    return StructuredTool.from_function(
        func=None,
        coroutine=invoke,
        name=contract["name"],
        description=contract["description"],
        args_schema=args_model,
        infer_schema=False,
    )
