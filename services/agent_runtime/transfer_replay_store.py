"""Process-local idempotency ledger for one-shot transfer-draft browser actions.

AG-UI sends a full transcript on every continuation, but adapters may fail to
reconstruct custom task metadata or tool-call arguments. This ledger retains
DRAFT_REQUESTED ownership across those re-entries. Pending/open reservations
are pinned; terminal history is pruned. The demo Compose stack runs one Agent
Runtime worker. Multi-worker deployments must use a shared durable store.
"""

from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from threading import RLock
from time import monotonic
from typing import Any

_MAX_ENTRIES = 4096
_TTL_SECONDS = 24 * 60 * 60
_LOCK = RLock()
_RECORDS: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()


def _identity(thread_id: str, turn_id: str) -> tuple[str, str]:
    """Use the globally stable customer-turn ID as the primary idempotency key.

    Thread identity is retained in the record for the one-active-draft rule, but
    it is deliberately not part of the primary key: AG-UI adapters can omit or
    re-key thread metadata while preserving the original Agent Turn ID.
    """
    return ("turn", str(turn_id or "").strip())


def _prune(now: float) -> None:
    # Never expire or evict an in-flight/open reservation: doing so would turn
    # a replay into permission to emit another one-shot browser mutation.
    terminal = {"closed", "accepted", "rejected"}
    expired = [
        key
        for key, value in _RECORDS.items()
        if str(value.get("status", "")) in terminal
        and now - float(value.get("updated_at", now)) > _TTL_SECONDS
    ]
    for key in expired:
        _RECORDS.pop(key, None)
    if len(_RECORDS) <= _MAX_ENTRIES:
        return
    # Prefer evicting old terminal records. If every record is active, allow a
    # temporary overflow rather than weaken at-most-once behavior.
    for key, value in list(_RECORDS.items()):
        if len(_RECORDS) <= _MAX_ENTRIES:
            break
        if str(value.get("status", "")) in terminal:
            _RECORDS.pop(key, None)


def get_transfer_draft_request(thread_id: str, turn_id: str) -> dict[str, Any] | None:
    """Return a copy of the exact turn's reserved draft action, if any."""
    key = _identity(thread_id, turn_id)
    if not key[1]:
        return None
    with _LOCK:
        _prune(monotonic())
        record = _RECORDS.get(key)
        if record is None:
            return None
        _RECORDS.move_to_end(key)
        return deepcopy(record)


def get_active_transfer_draft(thread_id: str) -> dict[str, Any] | None:
    """Return the most recent pending/open draft reservation in this thread."""
    thread = str(thread_id or "").strip()
    if not thread:
        return None
    active = {"pending", "open"}
    with _LOCK:
        _prune(monotonic())
        for key in list(reversed(_RECORDS)):
            record = _RECORDS[key]
            if (
                str(record.get("thread_id", "")) == thread
                and str(record.get("status", "")) in active
            ):
                _RECORDS.move_to_end(key)
                return deepcopy(record)
    return None


def reserve_transfer_draft_request(
    thread_id: str,
    turn_id: str,
    workflow: dict[str, Any],
) -> tuple[bool, dict[str, Any]]:
    """Atomically reserve one draft action; return the existing owner on replay.

    Only one pending/open draft may exist per conversation thread. This closes
    the race between concurrent AG-UI continuations before a browser receipt is
    returned, even when their serialized messages no longer contain the workflow
    metadata or parseable tool-call arguments.
    """
    key = _identity(thread_id, turn_id)
    normalized_thread = str(thread_id or "").strip()
    if not normalized_thread:
        raise ValueError("A transfer draft reservation requires a stable conversation thread ID")
    if not key[1]:
        raise ValueError("A transfer draft reservation requires a stable turn ID")
    workflow_id = str(workflow.get("workflow_id", ""))
    action_id = str(workflow.get("action_id", ""))
    if not workflow_id or not action_id or str(workflow.get("stage", "")) != "DRAFT_REQUESTED":
        raise ValueError("Only a validated DRAFT_REQUESTED workflow can be reserved")

    now = monotonic()
    with _LOCK:
        _prune(now)
        existing = _RECORDS.get(key)
        if existing is not None:
            _RECORDS.move_to_end(key)
            return False, deepcopy(existing)

        for other_key in list(reversed(_RECORDS)):
            other = _RECORDS[other_key]
            if str(other.get("thread_id", "")) == normalized_thread and str(
                other.get("status", "")
            ) in {"pending", "open"}:
                _RECORDS.move_to_end(other_key)
                return False, deepcopy(other)

        record = {
            "thread_id": normalized_thread,
            "turn_id": key[1],
            "workflow": deepcopy(workflow),
            "workflow_id": workflow_id,
            "action_id": action_id,
            "status": "pending",
            "pending_ack_emitted": False,
            "updated_at": now,
        }
        _RECORDS[key] = record
        _prune(now)
        return True, deepcopy(record)


def update_transfer_draft_request(
    thread_id: str,
    turn_id: str,
    workflow: dict[str, Any],
    status: str,
) -> dict[str, Any]:
    """Update a reservation from a verified receipt/context, preserving its pending notice."""
    key = _identity(thread_id, turn_id)
    workflow_id = str(workflow.get("workflow_id", ""))
    action_id = str(workflow.get("action_id", ""))
    normalized_thread = str(thread_id or "").strip()
    if not normalized_thread or not key[1] or not workflow_id or not action_id:
        raise ValueError(
            "A transfer lifecycle update requires its thread/turn/workflow/action identity"
        )
    normalized = str(status or "").casefold()
    if normalized not in {"pending", "open", "closed", "accepted", "rejected"}:
        raise ValueError("Unsupported transfer draft lifecycle status")
    now = monotonic()
    with _LOCK:
        _prune(now)
        existing = _RECORDS.get(key)
        if existing is not None and (
            existing.get("workflow_id") != workflow_id or existing.get("action_id") != action_id
        ):
            raise ValueError("Transfer lifecycle update does not match the reserved action")
        pending_notice = False
        if existing is not None:
            pending_notice = bool(existing.get("pending_ack_emitted", False))
        record = {
            "thread_id": normalized_thread,
            "turn_id": key[1],
            "workflow": deepcopy(workflow),
            "workflow_id": workflow_id,
            "action_id": action_id,
            "status": normalized,
            "pending_ack_emitted": pending_notice,
            "updated_at": now,
        }
        _RECORDS[key] = record
        _RECORDS.move_to_end(key)
        _prune(now)
        return deepcopy(record)


def mark_transfer_draft_pending_ack_emitted(
    thread_id: str,
    turn_id: str,
) -> dict[str, Any] | None:
    """Record a pending acknowledgement without changing lifecycle status.

    This is metadata-only and atomic so a stale pending response cannot
    overwrite a concurrently verified open/closed/accepted receipt.
    """
    key = _identity(thread_id, turn_id)
    if not key[1]:
        return None
    now = monotonic()
    with _LOCK:
        _prune(now)
        record = _RECORDS.get(key)
        if record is None:
            return None
        if str(record.get("status", "")).casefold() == "pending":
            record["pending_ack_emitted"] = True
            record["updated_at"] = now
        _RECORDS.move_to_end(key)
        return deepcopy(record)


def clear_transfer_replay_store() -> None:
    """Clear the in-memory ledger; exposed for isolated tests only."""
    with _LOCK:
        _RECORDS.clear()
