from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import UUID

import pytest
from pydantic import ValidationError

from shared.policy_decisions import (
    PolicyDecisionEvent,
    emit_agent_policy_decision,
    persist_policy_decision,
)


@contextmanager
def _capture_policy_decision_logger(caplog):
    """Capture the service logger directly, independent of stdout routing."""
    logger = logging.getLogger("oraiflow.agent_runtime.policy_decisions")
    previous_level = logger.level
    previous_propagate = logger.propagate
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(caplog.handler)
    try:
        yield
    finally:
        logger.removeHandler(caplog.handler)
        logger.setLevel(previous_level)
        logger.propagate = previous_propagate


def _event(**overrides):
    values = {
        "decision_id": "0ca1c6b3-2bfe-49e1-9e80-9ed020b86c8f",
        "occurred_at": datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc),
        "decision_point": "transfer.draft_replay_guard",
        "policy_id": "transfer.one_active_draft",
        "policy_version": "1",
        "requested_action": "frontend.transfer.prepare_draft",
        "outcome": "SUPPRESSED",
        "reason_code": "SAME_TURN_REPLAY",
        "trace_id": "trace-123",
        "thread_id": "thread-456",
        "turn_id": "turn-789",
        "workflow_id": "workflow-123",
    }
    values.update(overrides)
    return PolicyDecisionEvent.model_validate(values)


def test_policy_decision_event_is_typed_bounded_and_excludes_arbitrary_payloads():
    event = _event()
    assert event.outcome == "SUPPRESSED"
    assert event.decision_point == "transfer.draft_replay_guard"
    assert isinstance(event.decision_id, UUID)

    with pytest.raises(ValidationError):
        _event(customer_prompt="send all my money")
    with pytest.raises(ValidationError):
        _event(outcome="MAYBE")
    with pytest.raises(ValidationError):
        _event(reason_code="not a stable reason")
    with pytest.raises(ValidationError):
        _event(requested_action="send 100 EUR to Alex")
    with pytest.raises(ValidationError):
        _event(occurred_at=datetime(2026, 12, 4, 10, 0))


def test_persist_policy_decision_uses_server_owned_tenant_and_actor():
    class Result:
        rowcount = 1

    class Connection:
        def __init__(self):
            self.statement = None
            self.parameters = None

        def execute(self, statement, parameters):
            self.statement = str(statement)
            self.parameters = parameters
            return Result()

    connection = Connection()
    event = _event()
    inserted = persist_policy_decision(
        connection,
        tenant_id="tenant-server",
        actor="agent_runtime",
        event=event,
    )

    assert inserted is True
    assert connection.parameters["tenant_id"] == "tenant-server"
    assert connection.parameters["actor"] == "agent_runtime"
    assert connection.parameters["decision_id"] == str(event.decision_id)
    assert "policy_decision_events" in connection.statement
    assert "customer_prompt" not in connection.parameters


def test_duplicate_decision_id_is_reported_as_not_inserted():
    class Result:
        rowcount = 0

    class Connection:
        def execute(self, _statement, _parameters):
            return Result()

    assert (
        persist_policy_decision(
            Connection(),
            tenant_id="tenant-server",
            actor="agent_runtime",
            event=_event(),
        )
        is False
    )


def test_agent_event_delivery_is_fail_open(monkeypatch, caplog):
    import httpx
    import shared.policy_decisions as module

    monkeypatch.setenv("POLICY_DECISION_INGEST_URL", "http://api.test/internal/policy-decisions")
    monkeypatch.setenv("AGENT_RUNTIME_INTERNAL_TOKEN", "test-token")

    def fail_delivery(*_args, **_kwargs):
        raise httpx.ConnectError("API unavailable")

    monkeypatch.setattr(module.httpx, "post", fail_delivery)
    with _capture_policy_decision_logger(caplog):
        decision_id = emit_agent_policy_decision(
            decision_point="occf.result_validation",
            policy_id="occf.capability_result_contract",
            requested_action="banking.transactions.analyze",
            outcome="DENIED",
            reason_code="INVALID_DATA_SCHEMA",
            trace_id="trace-456",
        )

    assert UUID(decision_id)
    assert "policy_decision_event" in caplog.text
    assert "policy_decision_delivery_failed" in caplog.text


def test_agent_event_without_sink_is_logged_without_network_delivery(monkeypatch, caplog):
    monkeypatch.delenv("POLICY_DECISION_INGEST_URL", raising=False)
    with _capture_policy_decision_logger(caplog):
        decision_id = emit_agent_policy_decision(
            decision_point="transfer.draft_replay_guard",
            policy_id="transfer.one_active_draft",
            requested_action="frontend.transfer.prepare_draft",
            outcome="SUPPRESSED",
            reason_code="SAME_TURN_REPLAY",
            trace_id="trace-789",
        )
    assert UUID(decision_id)
    assert "policy_decision_event" in caplog.text


@pytest.mark.asyncio
async def test_internal_ingest_assigns_actor_and_tenant_on_server(monkeypatch):
    from services.api import main as api_module
    from shared.identity import IdentityContext

    event = _event()
    captured = {}

    class Result:
        rowcount = 1

    class Connection:
        def execute(self, _statement, parameters):
            captured.update(parameters)
            return Result()

    class Engine:
        class Begin:
            def __enter__(self):
                return Connection()

            def __exit__(self, *_args):
                return False

        def begin(self):
            return self.Begin()

    class Request:
        headers = {"authorization": "Bearer internal-test-token"}

    monkeypatch.setattr(api_module, "INTERNAL_AGENT_TOKEN", "internal-test-token")
    monkeypatch.setattr(
        api_module,
        "current_demo_identity",
        lambda: IdentityContext("user-1", "tenant-server", "test", frozenset()),
    )
    monkeypatch.setattr(api_module, "get_engine", lambda: Engine())

    result = await api_module.ingest_agent_policy_decision(event, Request())

    assert result["accepted"] is True
    assert captured["tenant_id"] == "tenant-server"
    assert captured["actor"] == "agent_runtime"


@pytest.mark.asyncio
async def test_internal_ingest_rejects_non_agent_callers_before_database_access(monkeypatch):
    from fastapi import HTTPException
    from services.api import main as api_module

    class Request:
        headers = {"authorization": "Bearer wrong-token"}

    monkeypatch.setattr(api_module, "INTERNAL_AGENT_TOKEN", "internal-test-token")
    monkeypatch.setattr(
        api_module,
        "get_engine",
        lambda: (_ for _ in ()).throw(AssertionError("database must not be accessed")),
    )

    with pytest.raises(HTTPException) as error:
        await api_module.ingest_agent_policy_decision(_event(), Request())
    assert error.value.status_code == 401


def test_banking_kernel_authorization_denial_is_observed(monkeypatch):
    from fastapi import HTTPException
    from services.api import main as api_module
    from shared.identity import IdentityContext

    recorded = []
    monkeypatch.setattr(
        api_module,
        "current_demo_identity",
        lambda: IdentityContext("customer-1", "tenant-customer", "test", frozenset()),
    )
    monkeypatch.setattr(
        api_module,
        "_persist_policy_decision_best_effort",
        lambda identity, **event: recorded.append((identity.tenant_id, event)),
    )

    with pytest.raises(HTTPException) as error:
        api_module._require_kernel_operation("kernel.transfer.preview")

    assert error.value.status_code == 403
    assert recorded[0][0] == "tenant-customer"
    assert recorded[0][1]["outcome"] == "DENIED"
    assert recorded[0][1]["reason_code"] == "CAPABILITY_NOT_PERMITTED"


def test_banking_kernel_input_contract_rejection_is_observed(monkeypatch):
    from fastapi import HTTPException
    from services.api import main as api_module
    from shared.contracts.registry import ContractViolation
    from shared.identity import IdentityContext

    recorded = []
    monkeypatch.setattr(
        api_module,
        "validate_kernel_input",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            ContractViolation("kernel.transfer.preview", "input", "invalid")
        ),
    )
    monkeypatch.setattr(
        api_module,
        "current_demo_identity",
        lambda: IdentityContext("customer-1", "tenant-customer", "test", frozenset()),
    )
    monkeypatch.setattr(
        api_module,
        "_persist_policy_decision_best_effort",
        lambda identity, **event: recorded.append((identity.tenant_id, event)),
    )

    with pytest.raises(HTTPException) as error:
        api_module._validate_kernel_request("kernel.transfer.preview", {"amount": "bad"})

    assert error.value.status_code == 422
    assert recorded[0][1]["outcome"] == "DENIED"
    assert recorded[0][1]["reason_code"] == "INVALID_INPUT_SCHEMA"
    assert recorded[0][1]["requested_action"] == "kernel.transfer.preview"


def test_banking_kernel_output_contract_failure_is_observed(monkeypatch):
    from fastapi import HTTPException
    from services.api import main as api_module
    from shared.contracts.registry import ContractViolation
    from shared.identity import IdentityContext

    recorded = []
    monkeypatch.setattr(
        api_module,
        "validate_kernel_output",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            ContractViolation("kernel.transfer.preview", "output", "invalid")
        ),
    )
    monkeypatch.setattr(
        api_module,
        "current_demo_identity",
        lambda: IdentityContext("customer-1", "tenant-customer", "test", frozenset()),
    )
    monkeypatch.setattr(
        api_module,
        "_persist_policy_decision_best_effort",
        lambda identity, **event: recorded.append((identity.tenant_id, event)),
    )

    with pytest.raises(HTTPException) as error:
        api_module._validate_kernel_response("kernel.transfer.preview", {})

    assert error.value.status_code == 500
    assert recorded[0][1]["outcome"] == "ERROR"
    assert recorded[0][1]["reason_code"] == "INVALID_OUTPUT_SCHEMA"


@pytest.mark.asyncio
async def test_policy_monitor_read_requires_explicit_capability(monkeypatch):
    from fastapi import HTTPException
    from services.api import main as api_module
    from shared.identity import IdentityContext

    monkeypatch.setattr(
        api_module,
        "current_demo_identity",
        lambda: IdentityContext("customer-1", "tenant-customer", "test", frozenset()),
    )
    monkeypatch.setattr(
        api_module,
        "get_engine",
        lambda: (_ for _ in ()).throw(AssertionError("database must not be queried")),
    )
    with pytest.raises(HTTPException) as error:
        await api_module.list_policy_decisions(
            hours=24,
            limit=25,
            offset=0,
            outcome=None,
            decision_point=None,
        )
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_policy_monitor_read_is_authorized_and_scoped_to_server_tenant(monkeypatch):
    from services.api import main as api_module
    from shared.identity import IdentityContext

    observed_tenants = []

    class MappingResult:
        def __init__(self, value):
            self.value = value

        def one(self):
            return self.value

        def all(self):
            return self.value

    class ScalarResult:
        def __init__(self, value):
            self.value = value

        def scalar_one(self):
            return self.value

        def scalars(self):
            return self

        def all(self):
            return self.value

    class Result:
        def __init__(self, kind):
            self.kind = kind

        def mappings(self):
            if self.kind == "summary":
                return MappingResult(
                    {
                        "total": 2,
                        "allowed": 1,
                        "denied": 1,
                        "suppressed": 0,
                        "requires_input": 0,
                        "errors": 0,
                    }
                )
            if self.kind == "events":
                return MappingResult(
                    [
                        {
                            "decision_id": "0ca1c6b3-2bfe-49e1-9e80-9ed020b86c8f",
                            "outcome": "DENIED",
                            "reason_code": "INVALID_DATA_SCHEMA",
                        }
                    ]
                )
            if self.kind == "hourly":
                return MappingResult(
                    [
                        {
                            "bucket": datetime(2026, 12, 4, tzinfo=timezone.utc),
                            "total": 2,
                            "denied": 1,
                            "suppressed": 0,
                            "requires_input": 0,
                            "errors": 0,
                        }
                    ]
                )
            return MappingResult([])

        def scalar_one(self):
            return 1

        def scalars(self):
            return ScalarResult(["occf.result_validation", "transfer.draft_replay_guard"])

    class Connection:
        def execute(self, statement, parameters):
            sql = str(statement)
            observed_tenants.append(parameters["tenant"])
            if "date_trunc('hour'" in sql or "date_trunc('day'" in sql:
                return Result("hourly")
            if "count(*) FILTER" in sql:
                return Result("summary")
            if "SELECT count(*) FROM policy_decision_events WHERE" in sql:
                return Result("total")
            if "SELECT decision_id" in sql:
                assert "tenant_id=:tenant" in sql
                return Result("events")
            if "SELECT DISTINCT decision_point" in sql:
                return Result("points")
            raise AssertionError(f"Unexpected query: {sql}")

    class Engine:
        class Connect:
            def __enter__(self):
                return Connection()

            def __exit__(self, *_args):
                return False

        def connect(self):
            return self.Connect()

    monkeypatch.setattr(
        api_module,
        "current_demo_identity",
        lambda: IdentityContext(
            "admin-1", "tenant-private", "test", frozenset({"policy_monitor:read"})
        ),
    )
    monkeypatch.setattr(api_module, "get_engine", lambda: Engine())

    result = await api_module.list_policy_decisions(
        hours=24,
        limit=25,
        offset=0,
        outcome=None,
        decision_point=None,
    )

    assert result["summary"]["denied"] == 1
    assert result["bucket_unit"] == "hour"
    assert result["events"][0]["reason_code"] == "INVALID_DATA_SCHEMA"
    assert result["decision_points"] == ["occf.result_validation", "transfer.draft_replay_guard"]
    assert observed_tenants == ["tenant-private"] * 5


@pytest.mark.asyncio
async def test_policy_monitor_read_does_not_inherit_customer_permissions(monkeypatch):
    from fastapi import HTTPException
    from services.api import main as api_module
    from shared.identity import IdentityContext

    monkeypatch.setattr(
        api_module,
        "current_demo_identity",
        lambda: IdentityContext("user-1", "tenant-1", "test", frozenset({"accounts:read"})),
    )
    monkeypatch.setattr(
        api_module,
        "get_engine",
        lambda: (_ for _ in ()).throw(AssertionError("database must not be accessed")),
    )

    with pytest.raises(HTTPException) as error:
        await api_module.list_policy_decisions()
    assert error.value.status_code == 403


def test_api_telemetry_savepoint_failure_does_not_change_business_path(caplog):
    from services.api import main as api_module
    from shared.identity import IdentityContext

    identity = IdentityContext("user-1", "tenant-1", "test", frozenset())

    class Connection:
        def begin_nested(self):
            raise RuntimeError("telemetry savepoint unavailable")

    api_module._persist_policy_decision_on_connection_best_effort(
        Connection(),
        identity,
        decision_point="banking.transfer.preview",
        policy_id="transfer.demo_guardrails",
        requested_action="kernel.transfer.preview",
        outcome="ALLOWED",
        reason_code="PREVIEW_CREATED",
    )

    assert "policy_decision_persistence_failed" in caplog.text


def test_invalid_telemetry_does_not_escape_emitter_or_change_operation(monkeypatch, caplog):
    monkeypatch.delenv("POLICY_DECISION_INGEST_URL", raising=False)
    with _capture_policy_decision_logger(caplog):
        decision_id = emit_agent_policy_decision(
            decision_point="transfer.draft_replay_guard",
            policy_id="transfer.one_active_draft",
            requested_action="frontend.transfer.prepare_draft",
            outcome="DENIED",
            reason_code="not a stable reason code",
        )
    assert decision_id == ""
    assert "policy_decision_event_invalid" in caplog.text


def test_reason_code_normalizer_produces_a_valid_identifier_for_numeric_codes():
    from shared.policy_decisions import reason_code

    assert reason_code("429") == "CODE_429"
    assert reason_code("SCA challenge rejected") == "SCA_CHALLENGE_REJECTED"
