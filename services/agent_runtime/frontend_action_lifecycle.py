"""Authoritative policy for recovering frontend actions from AG-UI snapshots.

This module owns the decision to replay a frontend action. Transport adapters may
encode approved decisions as AG-UI events, but they must not independently
reimplement capability effects, idempotency, or transfer ownership rules.
"""

from __future__ import annotations

from typing import Any

from services.agent_runtime.transfer_replay_store import get_transfer_draft_request
from shared.contracts.registry import (
    ContractViolation,
    capability_by_name,
    get_registry,
    validate_capability_input,
)


def _is_reserved_transfer_draft_snapshot_call(
    name: str,
    call_id: str,
    arguments: dict[str, Any],
    *,
    turn_id: str,
) -> bool:
    """Allow recovery only for the exact pending action reserved for this turn.

    The LangGraph-to-AG-UI adapter serializes assistant messages using the
    standard message fields (id, role, content, tool_calls and name); it does
    not carry LangChain ``additional_kwargs`` into MESSAGES_SNAPSHOT. ORAIflow
    therefore cannot use the typed task metadata attached to the AIMessage as
    a reliable snapshot owner marker. The process-local reservation ledger is
    the authoritative side channel: its key is the same current user-message ID
    used as Agent Turn ID when the action was reserved.

    Frontend mutations remain non-replayable by default. This one exception is
    admitted only when the latest request user ID has a pending server
    reservation whose workflow/action IDs AND all recipient/amount/account
    arguments match the snapshot tool call. An action already present in the
    browser request transcript is filtered separately before this check.
    """
    if name != "prepare_transfer_draft" or not call_id or not turn_id:
        return False
    action_id = str(arguments.get("action_id", "")).strip()
    workflow_id = str(arguments.get("workflow_id", "")).strip()
    if not action_id or call_id != action_id or not workflow_id:
        return False
    try:
        validate_capability_input("frontend.transfer.prepare_draft", arguments)
    except (ContractViolation, TypeError, ValueError):
        return False

    # The replay store's primary identity is the globally stable Agent Turn ID.
    # The empty argument is deliberately not a conversation fallback: active
    # draft admission is always scoped separately by the real conversation ID.
    reservation = get_transfer_draft_request("", turn_id)
    if not isinstance(reservation, dict) or reservation.get("status") != "pending":
        return False
    if (
        str(reservation.get("turn_id", "")) != turn_id
        or str(reservation.get("workflow_id", "")) != workflow_id
        or str(reservation.get("action_id", "")) != action_id
    ):
        return False

    workflow = reservation.get("workflow")
    if not isinstance(workflow, dict) or (
        str(workflow.get("stage", "")) != "DRAFT_REQUESTED"
        or str(workflow.get("workflow_id", "")) != workflow_id
        or str(workflow.get("action_id", "")) != action_id
    ):
        return False

    contact = workflow.get("contact")
    if not isinstance(contact, dict):
        return False
    expected = {
        "beneficiary": str(contact.get("full_name", "")),
        "beneficiary_contact_id": str(contact.get("contact_id", "")),
        "amount": str(workflow.get("amount", "")),
        "currency": str(workflow.get("currency", "")).upper(),
        "from_account_id": str(workflow.get("source_account_id", "")),
        "workflow_id": workflow_id,
        "action_id": action_id,
    }
    actual = {
        "beneficiary": str(arguments.get("beneficiary", "")),
        "beneficiary_contact_id": str(arguments.get("beneficiary_contact_id", "")),
        "amount": str(arguments.get("amount", "")),
        "currency": str(arguments.get("currency", "")).upper(),
        "from_account_id": str(arguments.get("from_account_id", "")),
        "workflow_id": workflow_id,
        "action_id": action_id,
    }
    return all(expected[key] and expected[key] == actual[key] for key in expected)


def _is_contract_safe_ui_state_snapshot_call(
    name: str,
    call_id: str,
    arguments: dict[str, Any],
) -> bool:
    """Validate an idempotent UI-only frontend action before snapshot recovery.

    Only explicitly agent/model-invocable actions whose registered effect is
    ``ui_state_only`` and whose retry contract declares idempotency are safe to
    reconstruct. The full capability input schema is checked before the action
    is serialized into AG-UI events. Draft preparation is deliberately excluded
    and must pass the stronger reservation-owner check instead.
    """
    registered = capability_by_name(name, kind="frontend")
    if not registered:
        return False
    capability_id, contract = registered
    authorization = contract.get("authorization") or {}
    execution = contract.get("execution") or {}
    if not (
        authorization.get("agent_invocable") is True
        and execution.get("effect") == "ui_state_only"
        and execution.get("idempotent") is True
        and execution.get("model_invocable") is True
    ):
        return False
    # Workspace navigation has an explicit per-action idempotency key. Keep it
    # tied to the AG-UI tool-call ID so an unrelated snapshot call cannot borrow
    # a valid navigation payload.
    action_id = arguments.get("action_id")
    if action_id is not None and str(action_id) != call_id:
        return False
    try:
        validate_capability_input(capability_id, arguments)
    except (ContractViolation, TypeError, ValueError):
        return False
    return True


def snapshot_recovery_tool_names() -> set[str]:
    """Return registered presentations, MCP reads and recoverable frontend actions."""
    registry = get_registry()
    names = set((registry.get("presentations") or {}).keys())
    for contract in (registry.get("capabilities") or {}).values():
        if not isinstance(contract, dict):
            continue
        name = str(contract.get("name") or "").strip()
        if not name:
            continue
        if contract.get("kind") == "mcp":
            names.add(name)
            continue
        if contract.get("kind") != "frontend":
            continue
        execution = contract.get("execution") or {}
        authorization = contract.get("authorization") or {}
        if (
            execution.get("effect") == "ui_state_only"
            and execution.get("idempotent") is True
            and execution.get("model_invocable") is True
            and authorization.get("agent_invocable") is True
        ):
            names.add(name)

    # Non-idempotent draft preparation is a separate, reservation-owned effect.
    draft_action = (registry.get("capabilities") or {}).get("frontend.transfer.prepare_draft", {})
    if (
        isinstance(draft_action, dict)
        and draft_action.get("kind") == "frontend"
        and draft_action.get("name") == "prepare_transfer_draft"
        and draft_action.get("authorization", {}).get("agent_invocable") is True
        and draft_action.get("execution", {}).get("effect") == "draft_only"
        and draft_action.get("execution", {}).get("model_invocable") is False
    ):
        names.add("prepare_transfer_draft")
    return names


def snapshot_non_replayable_tool_call_names() -> set[str]:
    """Return frontend actions that require explicit recovery authorization."""
    return {
        str(contract.get("name")).strip()
        for contract in (get_registry().get("capabilities") or {}).values()
        if isinstance(contract, dict)
        and contract.get("kind") == "frontend"
        and str(contract.get("name") or "").strip()
    }


def snapshot_recovery_tool_result_names() -> set[str]:
    """Return registered MCP tools whose result cards can be reconstructed."""
    return {
        str(contract.get("name")).strip()
        for contract in (get_registry().get("capabilities") or {}).values()
        if isinstance(contract, dict)
        and contract.get("kind") == "mcp"
        and str(contract.get("name") or "").strip()
    }


def authorize_snapshot_frontend_action(
    name: str,
    call_id: str,
    arguments: dict[str, Any],
    *,
    turn_id: str,
) -> tuple[bool, str]:
    """Authorize one frontend snapshot call from OCCF and its runtime owner.

    Return ``(allowed, reason_code)``. Idempotent UI-state actions are admitted
    from their registered contract and schema. Transfer drafts require an exact
    pending reservation match; no other non-idempotent action is replayable.
    """
    if not name or not call_id or not isinstance(arguments, dict):
        return False, "MISSING_ACTION_IDENTITY_OR_ARGUMENTS"
    if name == "prepare_transfer_draft":
        allowed = _is_reserved_transfer_draft_snapshot_call(
            name,
            call_id,
            arguments,
            turn_id=turn_id,
        )
        reason = "TRANSFER_RESERVATION_MATCHED" if allowed else "NO_MATCHING_PENDING_RESERVATION"
        return allowed, reason
    allowed = _is_contract_safe_ui_state_snapshot_call(name, call_id, arguments)
    return allowed, "UI_STATE_CONTRACT_MATCHED" if allowed else "NOT_IDEMPOTENT_UI_STATE_ACTION"
