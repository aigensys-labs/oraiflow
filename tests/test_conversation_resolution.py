from __future__ import annotations

from shared.conversation_resolution import (
    ConversationResolutionDecision,
    context_candidate_payload,
    resolve_conversation_context,
    validate_interpreted_resolution,
)
from shared.contracts.decision_routing import load_decision_routing_policy
from services.agent_runtime.task_interpretation import TurnInterpretationAssessment


def _offer(context_id: str = "offer-1") -> dict:
    return {
        "context_id": context_id,
        "profile_id": "assistant_offer",
        "context_type": "assistant_offer",
        "owner_message_id": "assistant-1",
        "status": "ACTIVE",
        "payload": {
            "article_id": "loan-repayments",
            "question": "How does principal reduce over time?",
            "topic_id": "LOAN_REPAYMENTS_AND_APR",
        },
    }


def test_shared_resolution_policy_is_configured_by_context_not_separate_algorithms():
    policy = load_decision_routing_policy().conversation_resolution
    profiles = {item.profile_id: item for item in policy.profiles}
    assert profiles["assistant_offer"].deterministic_strategies == ["binary_confirmation"]
    assert profiles["pending_task"].deterministic_strategies == []
    assert profiles["navigation_confirmation"].deterministic_strategies == ["binary_confirmation"]
    assert profiles["navigation_destination"].deterministic_strategies == [
        "exact_registered_selection",
        "binary_confirmation",
    ]
    assert profiles["contact_selection"].deterministic_strategies == ["exact_registered_selection"]
    assert profiles["recent_result"].deterministic_strategies == []
    assert "MODIFY_CONTEXT" in profiles["recent_result"].allowed_llm_actions
    assert policy.use_existing_interpretation_call is True
    assert policy.model_decisions_grant_authority is False


def test_high_confidence_confirmation_resolves_without_interpreter_fallback():
    for answer in ("yes", "yes please", "sure", "ok", "okay", "alright"):
        result = resolve_conversation_context(answer, [_offer()], profile_id="assistant_offer")
        assert result.status == "DETERMINISTIC", answer
        assert result.decision is not None
        assert result.decision.action == "ACCEPT_CONTEXT"
        assert result.decision.context_id == "offer-1"
        assert result.decision.confidence == 1.0


def test_compound_or_uncertain_reply_abstains_to_existing_interpreter():
    for answer in (
        "sure, but show me an example",
        "I am not sure; what would you recommend?",
        "what about credit scores instead?",
    ):
        result = resolve_conversation_context(answer, [_offer()], profile_id="assistant_offer")
        assert result.status == "NEEDS_INTERPRETATION", answer
        assert result.decision is None
        assert [item.context_id for item in result.candidates] == ["offer-1"]


def test_decline_is_deterministic_only_when_one_offer_is_active():
    result = resolve_conversation_context("not now", [_offer()], profile_id="assistant_offer")
    assert result.status == "DETERMINISTIC"
    assert result.decision.action == "DECLINE_CONTEXT"

    competing = resolve_conversation_context("yes", [_offer("offer-1"), _offer("offer-2")])
    assert competing.status == "NEEDS_INTERPRETATION"
    assert len(competing.candidates) == 2


def test_llm_resolution_must_reference_an_active_context_and_allowed_profile_action():
    decision = ConversationResolutionDecision(
        action="MODIFY_CONTEXT",
        context_id="offer-1",
        requested_aspect="show a numerical example",
        confidence=0.91,
    )
    valid, error = validate_interpreted_resolution(decision, [_offer()])
    assert error is None
    assert valid == decision

    stale, error = validate_interpreted_resolution(
        decision.model_copy(update={"context_id": "old-offer"}),
        [_offer()],
    )
    assert stale is None
    assert error == "DIALOGUE_CONTEXT_REFERENCE_NOT_ACTIVE"


def test_llm_cannot_use_offer_profile_to_select_an_unregistered_operation():
    decision = ConversationResolutionDecision(
        action="SELECT_CANDIDATE",
        context_id="offer-1",
        selected_candidate_id="contact-1",
    )
    validated, error = validate_interpreted_resolution(decision, [_offer()])
    assert validated is None
    assert error == "DIALOGUE_ACTION_NOT_ALLOWED_BY_PROFILE"


def test_new_request_and_topic_change_do_not_require_old_context_reference():
    for action in ("NEW_REQUEST", "CHANGE_TOPIC"):
        decision = ConversationResolutionDecision(action=action)
        validated, error = validate_interpreted_resolution(decision, [_offer()])
        assert error is None
        assert validated == decision


def test_interpreter_contract_accepts_optional_dialogue_resolution_without_capability_authority():
    assessment = TurnInterpretationAssessment.model_validate(
        {
            "schema_version": "1.0.0",
            "resolution": "RESOLVED",
            "tasks": [],
            "conversation_resolution": {
                "action": "ACCEPT_CONTEXT",
                "context_id": "offer-1",
                "confidence": 0.96,
                "evidence": "alright",
            },
        }
    )
    assert assessment.conversation_resolution.action == "ACCEPT_CONTEXT"
    schema = TurnInterpretationAssessment.model_json_schema()
    assert "capability_id" not in str(schema)
    assert "tool_name" not in str(schema)
    assert "conversation_resolution" in schema["properties"]


def test_interpreter_context_includes_profile_specific_allowed_outcomes():
    result = resolve_conversation_context(
        "what about APR?", [_offer()], profile_id="assistant_offer"
    )
    payload = context_candidate_payload(result)
    assert payload[0]["context_id"] == "offer-1"
    assert "MODIFY_CONTEXT" in payload[0]["allowed_llm_actions"]
    assert "NEW_REQUEST" in payload[0]["allowed_llm_actions"]


def test_model_context_projection_excludes_runtime_authority_and_execution_fields():
    from shared.conversation_resolution import ContextResolutionResult, ConversationContextCandidate

    candidate = ConversationContextCandidate(
        context_id="pending-1",
        profile_id="pending_task",
        context_type="pending_task",
        owner_message_id="assistant-1",
        payload={
            "intent_id": "TRANSACTION_ANALYSIS",
            "requested_outcome": "INFORMATION",
            "missing_fields": ["period"],
            "slots": {"merchant_query": "coffee"},
            "capability_id": "banking.transactions.analyze",
            "tool_name": "analyze_customer_transactions",
            "arguments": {"customer_id": "must-not-be-exposed"},
        },
    )
    projected = context_candidate_payload(
        ContextResolutionResult(
            status="NEEDS_INTERPRETATION",
            candidates=(candidate,),
            profile_id="pending_task",
        )
    )
    assert projected[0]["payload"] == {
        "intent_id": "TRANSACTION_ANALYSIS",
        "requested_outcome": "INFORMATION",
        "missing_fields": ["period"],
        "slots": {"merchant_query": "coffee"},
    }
    assert "capability_id" not in str(projected)
    assert "tool_name" not in str(projected)
    assert "must-not-be-exposed" not in str(projected)


def test_recent_result_context_projects_only_the_approved_semantic_summary():
    from shared.conversation_resolution import ContextResolutionResult, ConversationContextCandidate

    candidate = ConversationContextCandidate(
        context_id="recent-result-answer-1",
        profile_id="recent_result",
        context_type="active_topic",
        owner_message_id="answer-1",
        payload={
            "intent_id": "TRANSACTION_ANALYSIS",
            "previous_question": "How much did I spend on transit last week?",
            "slots": {"period": "last_7_days", "flow": "outflows"},
            "entities": {"category_query": "TRANSPORT"},
            "result_outcome": "EMPTY",
            "capability_id": "banking.transactions.analyze",
            "tool_name": "analyze_customer_transactions",
            "arguments": {"account_id": "must-not-be-exposed"},
        },
    )
    result = ContextResolutionResult(
        status="NEEDS_INTERPRETATION",
        candidates=(candidate,),
        profile_id="recent_result",
    )
    projected = context_candidate_payload(result)

    assert projected[0]["payload"] == {
        "intent_id": "TRANSACTION_ANALYSIS",
        "previous_question": "How much did I spend on transit last week?",
        "slots": {"period": "last_7_days", "flow": "outflows"},
        "entities": {"category_query": "TRANSPORT"},
        "result_outcome": "EMPTY",
    }
    assert "capability_id" not in str(projected)
    assert "tool_name" not in str(projected)
    assert "must-not-be-exposed" not in str(projected)


def test_contact_profile_does_not_expose_candidate_or_runtime_ids_to_interpreter():
    policy = load_decision_routing_policy().conversation_resolution
    profile = next(item for item in policy.profiles if item.profile_id == "contact_selection")
    assert profile.model_context_fields == []
    assert profile.allowed_deterministic_actions == ["SELECT_CANDIDATE"]
    assert "SELECT_CANDIDATE" not in profile.allowed_llm_actions


def test_cross_profile_competition_abstains_instead_of_capturing_a_short_confirmation():
    navigation = {
        "context_id": "nav-1",
        "profile_id": "navigation_confirmation",
        "context_type": "selection",
        "owner_message_id": "assistant-nav",
        "status": "ACTIVE",
        "payload": {"workspace": "Academy", "stage": "AWAITING_CONFIRMATION"},
    }
    result = resolve_conversation_context("yes", [_offer(), navigation])
    assert result.status == "NEEDS_INTERPRETATION"
    assert result.decision is None
    assert {item.profile_id for item in result.candidates} == {
        "assistant_offer",
        "navigation_confirmation",
    }


def test_legacy_pending_task_payload_defaults_to_task_interaction_kind():
    from shared.pending_task import PendingTaskContext

    legacy = PendingTaskContext.model_validate(
        {
            "schema_version": "1.0.0",
            "task_id": "legacy-task-1",
            "domain": "application",
            "intent_id": "WORKSPACE_NAVIGATION",
            "stage": "AWAITING_DESTINATION",
            "status": "ACTIVE",
            "state": {"destination_query": "open"},
        }
    )
    assert legacy.interaction_kind == "task"


def _navigation_destination(context_id: str = "nav-1") -> dict:
    return {
        "context_id": context_id,
        "profile_id": "navigation_destination",
        "context_type": "selection",
        "owner_message_id": "assistant-nav-1",
        "status": "ACTIVE",
        "payload": {
            "destination_query": "take me there",
            "workspace_options": [
                {"candidate_id": "Academy", "label": "Academy", "aliases": ["learning area"]},
                {"candidate_id": "Accounts", "label": "Accounts", "aliases": ["my accounts"]},
            ],
        },
    }


def test_navigation_destination_exact_registered_selection_uses_shared_engine():
    result = resolve_conversation_context("Academy", [_navigation_destination()])
    assert result.status == "DETERMINISTIC"
    assert result.profile_id == "navigation_destination"
    assert result.strategy_id == "exact_registered_selection"
    assert result.decision.action == "SELECT_CANDIDATE"
    assert result.decision.selected_candidate_id == "Academy"


def test_navigation_destination_cancellation_uses_shared_confirmation_strategy():
    for answer in ("no thanks", "cancel", "not now"):
        result = resolve_conversation_context(answer, [_navigation_destination()])
        assert result.status == "DETERMINISTIC", answer
        assert result.profile_id == "navigation_destination"
        assert result.decision.action == "DECLINE_CONTEXT"


def test_indirect_navigation_destination_abstains_to_existing_interpreter():
    result = resolve_conversation_context("the learning area", [_navigation_destination()])
    assert result.status == "NEEDS_INTERPRETATION"
    assert result.decision is None
    assert result.candidates[0].context_id == "nav-1"


def test_llm_navigation_selection_must_name_a_current_registered_candidate():
    decision = ConversationResolutionDecision(
        action="SELECT_CANDIDATE",
        context_id="nav-1",
        selected_candidate_id="Academy",
    )
    valid, error = validate_interpreted_resolution(decision, [_navigation_destination()])
    assert error is None
    assert valid == decision

    invalid, error = validate_interpreted_resolution(
        decision.model_copy(update={"selected_candidate_id": "Admin"}),
        [_navigation_destination()],
    )
    assert invalid is None
    assert error == "DIALOGUE_CANDIDATE_NOT_AVAILABLE"


def test_navigation_destination_competing_with_offer_defers_to_interpreter():
    result = resolve_conversation_context(
        "Academy",
        [_navigation_destination(), _offer()],
    )
    assert result.status == "NEEDS_INTERPRETATION"
    assert result.decision is None
    assert {item.profile_id for item in result.candidates} == {
        "navigation_destination",
        "assistant_offer",
    }
