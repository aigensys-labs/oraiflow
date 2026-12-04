"""Shared, privacy-minimizing policy-decision telemetry contract.

This records decisions made by existing enforcement owners. It is not an
authorization service and must never change the outcome of the operation being
observed. Raw customer text, payment values and beneficiary data are excluded.
"""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text

logger = logging.getLogger("oraiflow.agent_runtime.policy_decisions")

PolicyOutcome = Literal["ALLOWED", "DENIED", "SUPPRESSED", "REQUIRES_INPUT", "ERROR"]


class PolicyDecisionEvent(BaseModel):
    """Normalized, non-sensitive record of one existing enforcement decision."""

    model_config = ConfigDict(extra="forbid")

    decision_id: UUID = Field(default_factory=uuid4)
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    decision_point: str = Field(min_length=3, max_length=100, pattern=r"^[a-z][a-z0-9_.-]+$")
    policy_id: str = Field(min_length=3, max_length=100, pattern=r"^[a-z][a-z0-9_.-]+$")
    policy_version: str = Field(
        default="1",
        min_length=1,
        max_length=40,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$",
    )
    requested_action: str = Field(
        min_length=2,
        max_length=120,
        pattern=r"^[a-z][a-z0-9_.-]+$",
    )
    outcome: PolicyOutcome
    reason_code: str = Field(min_length=2, max_length=100, pattern=r"^[A-Z][A-Z0-9_]+$")
    trace_id: str | None = Field(default=None, max_length=160)
    thread_id: str | None = Field(default=None, max_length=160)
    turn_id: str | None = Field(default=None, max_length=160)
    workflow_id: str | None = Field(default=None, max_length=160)

    @field_validator("occurred_at")
    @classmethod
    def require_timezone_aware_timestamp(cls, value: datetime) -> datetime:
        """Reject ambiguous timestamps and normalize accepted values to UTC."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone")
        return value.astimezone(timezone.utc)


def build_policy_decision_event(**values) -> PolicyDecisionEvent:
    """Validate and build a normalized decision event at an enforcement owner."""
    return PolicyDecisionEvent.model_validate(values)


def persist_policy_decision(
    conn,
    *,
    tenant_id: str,
    actor: str,
    event: PolicyDecisionEvent | dict,
) -> bool:
    """Persist one decision event using server-owned tenant and actor values."""
    normalized = (
        event
        if isinstance(event, PolicyDecisionEvent)
        else PolicyDecisionEvent.model_validate(event)
    )
    result = conn.execute(
        text("""
        INSERT INTO policy_decision_events(
            decision_id, tenant_id, occurred_at, decision_point, policy_id,
            policy_version, actor, requested_action, outcome, reason_code,
            trace_id, thread_id, turn_id, workflow_id
        ) VALUES (
            :decision_id, :tenant_id, :occurred_at, :decision_point, :policy_id,
            :policy_version, :actor, :requested_action, :outcome, :reason_code,
            :trace_id, :thread_id, :turn_id, :workflow_id
        ) ON CONFLICT (decision_id) DO NOTHING
    """),
        {
            "decision_id": str(normalized.decision_id),
            "tenant_id": tenant_id,
            "occurred_at": normalized.occurred_at,
            "decision_point": normalized.decision_point,
            "policy_id": normalized.policy_id,
            "policy_version": normalized.policy_version,
            "actor": actor,
            "requested_action": normalized.requested_action,
            "outcome": normalized.outcome,
            "reason_code": normalized.reason_code,
            "trace_id": normalized.trace_id,
            "thread_id": normalized.thread_id,
            "turn_id": normalized.turn_id,
            "workflow_id": normalized.workflow_id,
        },
    )
    return bool(result.rowcount)


def emit_agent_policy_decision(**values) -> str:
    """Emit an Agent Runtime decision to the authenticated API sink, fail-open.

    Delivery is deliberately best-effort: a telemetry outage must not change
    capability validation, transfer replay handling or customer-visible work.
    When no sink URL is configured, the normalized event remains in service logs.
    """
    try:
        event = build_policy_decision_event(**values)
        payload = event.model_dump(mode="json")
    except Exception as exc:  # Telemetry validation must never change the observed operation.
        logger.warning("policy_decision_event_invalid error=%s", type(exc).__name__)
        return ""
    logger.info("policy_decision_event %s", json.dumps(payload, sort_keys=True))
    url = os.getenv("POLICY_DECISION_INGEST_URL", "").strip()
    if not url:
        return str(event.decision_id)
    token = os.getenv("AGENT_RUNTIME_INTERNAL_TOKEN", "").strip()
    if not token:
        logger.warning(
            "policy_decision_delivery_failed decision_id=%s reason=INTERNAL_TOKEN_MISSING",
            event.decision_id,
        )
        return str(event.decision_id)
    try:
        timeout = httpx.Timeout(connect=0.15, read=0.2, write=0.15, pool=0.1)
        response = httpx.post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
        )
        response.raise_for_status()
    except Exception as exc:  # Any telemetry transport failure is non-fatal to the caller.
        logger.warning(
            "policy_decision_delivery_failed decision_id=%s error=%s",
            event.decision_id,
            type(exc).__name__,
        )
    return str(event.decision_id)


def reason_code(value: str, fallback: str = "POLICY_REJECTED") -> str:
    """Convert an internal reason label into a stable, bounded reason code."""
    normalized = re.sub(r"[^A-Z0-9]+", "_", str(value or "").upper()).strip("_")
    if not normalized:
        return fallback
    if not normalized[0].isalpha():
        normalized = f"CODE_{normalized}"
    return normalized[:100]
