from concurrent.futures import ThreadPoolExecutor

from services.agent_runtime.transfer_replay_store import (
    clear_transfer_replay_store,
    get_active_transfer_draft,
    get_transfer_draft_request,
    mark_transfer_draft_pending_ack_emitted,
    reserve_transfer_draft_request,
    update_transfer_draft_request,
)


def _workflow(workflow_id="trf-test", action_id="act-test"):
    return {
        "workflow_id": workflow_id,
        "action_id": action_id,
        "stage": "DRAFT_REQUESTED",
        "amount": "50",
        "currency": "EUR",
    }


def test_concurrent_replays_reserve_only_one_draft_action_per_turn():
    clear_transfer_replay_store()
    workflow = _workflow()

    def reserve(_index):
        return reserve_transfer_draft_request("thread-1", "turn-1", workflow)[0]

    with ThreadPoolExecutor(max_workers=12) as executor:
        outcomes = list(executor.map(reserve, range(48)))

    assert sum(outcomes) == 1
    stored = get_transfer_draft_request("thread-1", "turn-1")
    assert stored["workflow_id"] == workflow["workflow_id"]
    assert stored["action_id"] == workflow["action_id"]
    assert stored["status"] == "pending"
    assert stored["pending_ack_emitted"] is False
    clear_transfer_replay_store()


def test_only_one_pending_or_open_draft_is_allowed_per_thread():
    clear_transfer_replay_store()
    first = _workflow("trf-first", "act-first")
    second = _workflow("trf-second", "act-second")

    assert reserve_transfer_draft_request("thread-1", "turn-1", first)[0] is True
    reserved, existing = reserve_transfer_draft_request("thread-1", "turn-2", second)
    assert reserved is False
    assert existing["workflow_id"] == "trf-first"
    assert get_active_transfer_draft("thread-1")["action_id"] == "act-first"
    clear_transfer_replay_store()


def test_closed_draft_releases_thread_but_same_turn_remains_terminal():
    clear_transfer_replay_store()
    first = _workflow("trf-first", "act-first")
    reserve_transfer_draft_request("thread-1", "turn-1", first)
    closed = {**first, "stage": "DISMISSED", "last_action_status": "dismissed"}
    update_transfer_draft_request("thread-1", "turn-1", closed, "closed")

    second = _workflow("trf-second", "act-second")
    assert reserve_transfer_draft_request("thread-1", "turn-2", second)[0] is True
    same_turn_reserved, same_turn_record = reserve_transfer_draft_request(
        "thread-1",
        "turn-1",
        first,
    )
    assert same_turn_reserved is False
    assert same_turn_record["status"] == "closed"
    clear_transfer_replay_store()


def test_same_agent_turn_id_deduplicates_even_if_thread_metadata_is_rekeyed():
    clear_transfer_replay_store()
    workflow = _workflow()
    assert reserve_transfer_draft_request("thread-original", "agent-turn-unique", workflow)[0]

    reserved, existing = reserve_transfer_draft_request(
        "thread-reconstructed",
        "agent-turn-unique",
        _workflow("trf-replay", "act-replay"),
    )

    assert reserved is False
    assert existing["workflow_id"] == workflow["workflow_id"]
    assert existing["action_id"] == workflow["action_id"]
    clear_transfer_replay_store()


def test_pending_and_open_reservations_are_never_expired(monkeypatch):
    import services.agent_runtime.transfer_replay_store as store

    clear_transfer_replay_store()
    clock = [100.0]
    monkeypatch.setattr(store, "monotonic", lambda: clock[0])
    workflow = _workflow()
    assert reserve_transfer_draft_request("thread-1", "turn-pending", workflow)[0]

    clock[0] += store._TTL_SECONDS + 1
    assert get_transfer_draft_request("thread-1", "turn-pending")["status"] == "pending"

    open_workflow = {**workflow, "stage": "DRAFT_OPENED"}
    update_transfer_draft_request("thread-1", "turn-pending", open_workflow, "open")
    clock[0] += store._TTL_SECONDS + 1
    assert get_transfer_draft_request("thread-1", "turn-pending")["status"] == "open"
    clear_transfer_replay_store()


def test_capacity_pressure_does_not_evict_active_draft_reservations(monkeypatch):
    import services.agent_runtime.transfer_replay_store as store

    clear_transfer_replay_store()
    monkeypatch.setattr(store, "_MAX_ENTRIES", 1)
    first = _workflow("trf-first", "act-first")
    second = _workflow("trf-second", "act-second")
    assert reserve_transfer_draft_request("thread-1", "turn-1", first)[0]
    assert reserve_transfer_draft_request("thread-2", "turn-2", second)[0]
    assert get_transfer_draft_request("thread-1", "turn-1")["workflow_id"] == "trf-first"
    assert get_transfer_draft_request("thread-2", "turn-2")["workflow_id"] == "trf-second"
    clear_transfer_replay_store()


def test_pending_acknowledgement_marker_survives_open_receipt_transition():
    clear_transfer_replay_store()
    workflow = _workflow()
    assert reserve_transfer_draft_request("thread-1", "turn-pending", workflow)[0]

    notified = mark_transfer_draft_pending_ack_emitted("thread-1", "turn-pending")
    assert notified is not None
    assert notified["status"] == "pending"
    assert notified["pending_ack_emitted"] is True

    opened_workflow = {**workflow, "stage": "DRAFT_OPENED"}
    opened = update_transfer_draft_request(
        "thread-1",
        "turn-pending",
        opened_workflow,
        "open",
    )
    assert opened["status"] == "open"
    assert opened["pending_ack_emitted"] is True
    clear_transfer_replay_store()


def test_marking_pending_ack_does_not_regress_a_concurrently_open_reservation():
    clear_transfer_replay_store()
    workflow = _workflow()
    assert reserve_transfer_draft_request("thread-1", "turn-1", workflow)[0]

    opened_workflow = {**workflow, "stage": "DRAFT_OPENED"}
    update_transfer_draft_request("thread-1", "turn-1", opened_workflow, "open")
    latest = mark_transfer_draft_pending_ack_emitted("thread-1", "turn-1")

    assert latest is not None
    assert latest["status"] == "open"
    assert latest["pending_ack_emitted"] is False
    clear_transfer_replay_store()


def test_active_draft_reservations_are_isolated_by_conversation_thread():
    clear_transfer_replay_store()
    first = _workflow("trf-lucas", "act-lucas")
    assert reserve_transfer_draft_request("thread-lucas", "turn-lucas", first)[0]

    assert get_active_transfer_draft("thread-lucas")["workflow_id"] == "trf-lucas"
    assert get_active_transfer_draft("thread-anna") is None
    assert get_active_transfer_draft("") is None
    clear_transfer_replay_store()


def test_transfer_reservation_rejects_missing_conversation_identity():
    import pytest

    clear_transfer_replay_store()
    with pytest.raises(ValueError, match="stable conversation thread ID"):
        reserve_transfer_draft_request("", "turn-1", _workflow())
    clear_transfer_replay_store()
