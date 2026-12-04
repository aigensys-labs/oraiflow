"""Behavior tests for the standalone OCCF read-capability execution owner."""

from __future__ import annotations

import asyncio
import json

from services.agent_runtime.capability_execution import execute_read_capability
from services.agent_runtime.execution_errors import MCPToolExecutionError
from shared.contracts.registry import create_result_envelope


def _empty_transactions_envelope(trace_id: str = "provider-trace") -> str:
    return json.dumps(
        create_result_envelope(
            "banking.transactions.recent",
            "EMPTY",
            data=[],
            trace_id=trace_id,
        )
    )


def test_read_executor_strips_interpretation_transport_before_connector_call():
    calls = []

    async def connector(name, arguments):
        calls.append((name, arguments))
        return _empty_transactions_envelope()

    raw = asyncio.run(
        execute_read_capability(
            "get_recent_transactions",
            {
                "limit": 6,
                "orai_intent_id": "RECENT_TRANSACTIONS",
                "orai_slots": {"limit": "6"},
                "interpretation_assessment": {"intent_id": "RECENT_TRANSACTIONS"},
            },
            connector=connector,
            trace_id_provider=lambda: "runtime-trace",
        )
    )

    result = json.loads(raw)
    assert calls == [("get_recent_transactions", {"limit": 6})]
    assert result["outcome"] == "EMPTY"
    assert result["trace_id"] == "runtime-trace"
    assert result["evidence"]["provider_trace_id"] == "provider-trace"


def test_read_executor_records_successful_empty_read_as_allowed(monkeypatch):
    decisions = []
    import services.agent_runtime.capability_execution as module

    monkeypatch.setattr(
        module, "emit_agent_policy_decision", lambda **values: decisions.append(values)
    )

    async def connector(_name, _arguments):
        return _empty_transactions_envelope("provider-empty-trace")

    raw = asyncio.run(
        execute_read_capability(
            "get_recent_transactions",
            {"limit": 6},
            connector=connector,
            trace_id_provider=lambda: "runtime-trace",
        )
    )

    assert json.loads(raw)["outcome"] == "EMPTY"
    assert decisions == [
        {
            "decision_point": "occf.capability_execution",
            "policy_id": "occf.capability_execution_policy",
            "requested_action": "banking.transactions.recent",
            "outcome": "ALLOWED",
            "reason_code": "READ_COMPLETED_EMPTY",
            "trace_id": "runtime-trace",
        }
    ]


def test_read_executor_rejects_invalid_input_without_calling_connector(monkeypatch):
    calls = []
    decisions = []

    import services.agent_runtime.capability_execution as module

    monkeypatch.setattr(
        module, "emit_agent_policy_decision", lambda **values: decisions.append(values)
    )

    async def connector(name, arguments):
        calls.append((name, arguments))
        return _empty_transactions_envelope()

    raw = asyncio.run(
        execute_read_capability(
            "get_recent_transactions",
            {"limit": 6, "unexpected": "value"},
            connector=connector,
            trace_id_provider=lambda: "runtime-trace",
        )
    )

    result = json.loads(raw)
    assert calls == []
    assert result["outcome"] == "INVALID_INPUT"
    assert result["error"]["code"] == "INVALID_INPUT"
    assert decisions[0]["outcome"] == "DENIED"
    assert decisions[0]["reason_code"] == "INVALID_INPUT_SCHEMA"


def test_read_executor_does_not_retry_application_tool_errors(monkeypatch):
    calls = []
    decisions = []

    import services.agent_runtime.capability_execution as module

    monkeypatch.setattr(
        module, "emit_agent_policy_decision", lambda **values: decisions.append(values)
    )

    async def connector(name, arguments):
        calls.append((name, arguments))
        raise MCPToolExecutionError(name)

    raw = asyncio.run(
        execute_read_capability(
            "get_recent_transactions",
            {"limit": 6},
            connector=connector,
            trace_id_provider=lambda: "runtime-trace",
        )
    )

    result = json.loads(raw)
    assert len(calls) == 1
    assert result["outcome"] == "REJECTED"
    assert result["error"] == {"code": "MCP_TOOL_EXECUTION_FAILED", "retryable": False}
    assert decisions[0]["outcome"] == "ERROR"
    assert decisions[0]["reason_code"] == "MCP_TOOL_EXECUTION_FAILED"


def test_read_executor_rejects_invalid_connector_payload_and_records_reason(monkeypatch):
    decisions = []
    import services.agent_runtime.capability_execution as module

    monkeypatch.setattr(
        module, "emit_agent_policy_decision", lambda **values: decisions.append(values)
    )

    async def connector(_name, _arguments):
        return "not-json"

    raw = asyncio.run(
        execute_read_capability(
            "get_recent_transactions",
            {"limit": 6},
            connector=connector,
            trace_id_provider=lambda: "runtime-trace",
        )
    )

    result = json.loads(raw)
    assert result["outcome"] == "INVALID_RESPONSE"
    assert decisions[0]["outcome"] == "DENIED"
    assert decisions[0]["reason_code"] == "INVALID_CONNECTOR_ENVELOPE"


def test_read_executor_retries_only_the_registered_idempotent_transport_failure():
    calls = []

    async def connector(name, arguments):
        calls.append((name, arguments))
        if len(calls) == 1:
            raise RuntimeError("temporary transport failure")
        return _empty_transactions_envelope("provider-retry-trace")

    raw = asyncio.run(
        execute_read_capability(
            "get_recent_transactions",
            {"limit": 6},
            connector=connector,
            trace_id_provider=lambda: "runtime-trace",
        )
    )

    result = json.loads(raw)
    assert len(calls) == 2
    assert calls[0] == calls[1] == ("get_recent_transactions", {"limit": 6})
    assert result["outcome"] == "EMPTY"
    assert result["evidence"]["provider_trace_id"] == "provider-retry-trace"
