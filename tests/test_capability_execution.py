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


def test_read_executor_rejects_invalid_input_without_calling_connector():
    calls = []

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


def test_read_executor_does_not_retry_application_tool_errors():
    calls = []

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
