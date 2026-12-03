"""Regression tests for complete, composable financial-analysis requests."""

from types import SimpleNamespace

import pytest

from services.agent_runtime.academy import academy_direct_guidance_for_request
from services.agent_runtime.intent_contracts import discover_intent_candidates
from services.agent_runtime.task_interpretation import (
    InterpretedTask,
    TaskEvidence,
    safe_recent_transaction_analysis_assessment,
    safe_transaction_analysis_assessment,
)
from services.agent_runtime.task_planner import plan_interpreted_task
from shared.contracts.registry import (
    get_registry,
    match_semantic_concepts,
    semantic_concept_slot_conflicts,
)


def _human(content: str, message_id: str) -> SimpleNamespace:
    return SimpleNamespace(type="human", id=message_id, content=content)


def _planned_read(question: str, *, conversation: str | None = None, messages=None) -> dict:
    candidates = discover_intent_candidates(question, limit=8)
    assessment = safe_transaction_analysis_assessment(question, candidates)
    assert assessment is not None, question
    planned = plan_interpreted_task(
        assessment.tasks[0],
        sources={
            "current_turn": question,
            "conversation": conversation or question,
        },
        messages=messages or [_human(question, "current-question")],
        context={},
    )
    assert planned["status"] == "PLANNED", planned
    return planned


def _recent_context(question: str, plan: dict, context_id: str) -> dict:
    evidence = {
        item["field"]: item["quote"]
        for item in plan.get("semantic_evidence", [])
        if isinstance(item, dict) and item.get("field") != "intent" and item.get("quote")
    }
    return {
        "context_id": context_id,
        "profile_id": "recent_result",
        "context_type": "active_topic",
        "owner_message_id": f"answer-{context_id}",
        "status": "ACTIVE",
        "payload": {
            "intent_id": "TRANSACTION_ANALYSIS",
            "previous_question": question,
            "slots": plan["semantic_slots"],
            "entities": plan["semantic_entities"],
            "semantic_evidence": evidence,
            "result_outcome": "SUCCESS",
        },
    }


def test_total_income_last_year_is_historical_inflow_read_not_academy_education():
    question = "What was my total income in last year?"
    planned = _planned_read(question)

    assert planned["arguments"]["period"] == "last_calendar_year"
    assert planned["arguments"]["flow"] == "inflows"
    assert planned["arguments"]["measure"] == "sum"
    assert planned["arguments"]["include_transfers"] is False
    assert academy_direct_guidance_for_request(question) is None


def test_last_calendar_year_is_distinct_from_rolling_past_year():
    questions = {
        "What was my total income last year?": "last_calendar_year",
        "What was my total income in the previous calendar year?": "last_calendar_year",
        "What was my total income over the past year?": "last_365_days",
        "What was my total income in the last 365 days?": "last_365_days",
        "How much did I earn over the last 12 months?": "last_365_days",
        "How much did I earn in the last twelve months?": "last_365_days",
        "What was my salary over the past 12 months?": "last_365_days",
    }
    for question, expected_period in questions.items():
        planned = _planned_read(question)
        assert planned["arguments"]["period"] == expected_period, (question, planned)


def test_income_and_outgoing_spending_are_distinct_registered_concepts():
    question = "What was my total income and expenses last year?"
    concepts = {item["concept_id"] for item in match_semantic_concepts(question)}
    assert "FINANCIAL_INCOMING_ACTIVITY" in concepts
    assert "FINANCIAL_OUTGOING_ACTIVITY" in concepts
    assert semantic_concept_slot_conflicts(question, "TRANSACTION_ANALYSIS") == {
        "flow": ("inflows", "outflows"),
    }


@pytest.mark.parametrize(
    "proposed_flow, proposed_slots",
    [
        ("inflows", {"flow": "inflows", "analysis_mode": "recurring_inflows"}),
        ("outflows", {"flow": "outflows", "transfer_scope": "category_transfers_only"}),
    ],
)
def test_compound_incoming_and_outgoing_request_cannot_execute_one_partial_task(
    proposed_flow: str,
    proposed_slots: dict[str, str],
):
    question = "Did I receive salary and send money?"
    task = InterpretedTask(
        intent_id="TRANSACTION_ANALYSIS",
        requested_outcome="INFORMATION",
        resolution="READY",
        slots=proposed_slots,
        evidence=[
            TaskEvidence(field="intent", source="current_turn", quote=question),
            TaskEvidence(field="flow", source="current_turn", quote=question),
            TaskEvidence(
                field="analysis_mode" if proposed_flow == "inflows" else "transfer_scope",
                source="current_turn",
                quote=question,
            ),
        ],
        intent_confidence=0.99,
        slot_confidence=0.99,
    )

    planned = plan_interpreted_task(
        task,
        sources={"current_turn": question, "conversation": question},
        messages=[_human(question, f"compound-{proposed_flow}")],
        context={},
    )

    assert planned["status"] == "CLARIFICATION_REQUIRED"
    assert planned["reason_code"] == "COMPOUND_FINANCIAL_EVENTS_REQUIRE_SEPARATE_ANALYSIS"
    assert "incoming income" in planned["clarification_question"]
    assert "outgoing" in planned["clarification_question"]
    assert "arguments" not in planned


def test_income_only_request_excludes_internal_transfer_category_by_default():
    question = "Did I receive salary recently?"
    planned = _planned_read(question)
    assert planned["arguments"]["flow"] == "inflows"
    assert planned["arguments"]["analysis_mode"] == "recurring_inflows"
    assert planned["arguments"]["include_transfers"] is False


def test_three_turn_category_follow_up_preserves_the_original_analysis_frame():
    first_question = "How much did I spend on transport last month?"
    first_plan = _planned_read(first_question)
    assert first_plan["semantic_slots"]["period"] == "last_month"
    assert first_plan["semantic_slots"]["flow"] == "outflows"
    assert first_plan["semantic_slots"]["measure"] == "sum"

    second_question = "and coffee?"
    second_context = _recent_context(first_question, first_plan, "transport-1")
    second_assessment = safe_recent_transaction_analysis_assessment(
        second_question,
        second_context,
        discover_intent_candidates(second_question, limit=8),
    )
    assert second_assessment is not None
    second_plan = plan_interpreted_task(
        second_assessment.tasks[0],
        sources={
            "current_turn": second_question,
            "conversation": f"{first_question}\n{second_question}",
        },
        messages=[
            _human(first_question, "question-1"),
            _human(second_question, "question-2"),
        ],
        context={},
    )
    assert second_plan["status"] == "PLANNED", second_plan
    assert second_plan["arguments"]["period"] == "last_month"
    assert second_plan["arguments"]["flow"] == "outflows"
    assert second_plan["arguments"]["measure"] == "sum"
    assert second_plan["arguments"]["merchant_query"] == "coffee"

    third_question = "and grocery?"
    third_context = _recent_context(second_question, second_plan, "coffee-2")
    third_assessment = safe_recent_transaction_analysis_assessment(
        third_question,
        third_context,
        discover_intent_candidates(third_question, limit=8),
    )
    assert third_assessment is not None
    third_plan = plan_interpreted_task(
        third_assessment.tasks[0],
        sources={
            "current_turn": third_question,
            "conversation": f"{first_question}\n{second_question}\n{third_question}",
        },
        messages=[
            _human(first_question, "question-1"),
            _human(second_question, "question-2"),
            _human(third_question, "question-3"),
        ],
        context={},
    )
    assert third_plan["status"] == "PLANNED", third_plan
    assert third_plan["arguments"]["period"] == "last_month"
    assert third_plan["arguments"]["flow"] == "outflows"
    assert third_plan["arguments"]["measure"] == "sum"
    assert third_plan["arguments"]["category_query"] == "GROCERIES"
    assert "merchant_query" not in third_plan["arguments"]
    assert third_plan["arguments"]["include_transfers"] is False


def test_transaction_period_contracts_include_last_calendar_year_everywhere():
    registry = get_registry()
    plan = registry["intents"]["TRANSACTION_ANALYSIS"]["execution_plan"]
    periods = plan["semantic_inputs"]["period"]["allowed_values"]
    mappings = plan["semantic_inputs"]["period"]["argument_mappings"]
    capability = registry["capabilities"]["banking.transactions.analyze"]
    assert "last_calendar_year" in periods
    assert mappings["last_calendar_year"] == {"period": "last_calendar_year"}
    assert capability["input_schema"]["properties"]["period"]["enum"] == periods
    assert capability["output_schema"]["properties"]["period"]["enum"] == periods


def test_net_cash_flow_is_a_personal_read_not_academy_education():
    question = "What was my net cash flow?"
    planned = _planned_read(question)

    assert planned["arguments"]["flow"] == "all"
    assert planned["arguments"]["analysis_mode"] == "net_cash_flow"
    assert planned["arguments"]["period"] == "last_30_days"
    assert planned["arguments"]["include_transfers"] is False
    assert academy_direct_guidance_for_request(question) is None


def test_general_cash_flow_explanation_remains_academy_education():
    question = "Explain how cash flow works and how I can plan around bills."
    answer = academy_direct_guidance_for_request(question)
    assert answer is not None
    assert "Cash flow is about timing" in answer


def test_mixed_income_and_outgoing_question_gets_a_focused_pre_model_clarification():
    from services.agent_runtime.task_interpretation import (
        semantic_concept_conflict_clarification,
    )

    question = "Did I receive salary and send money?"
    clarification = semantic_concept_conflict_clarification(question)
    assert clarification is not None
    assert "incoming income" in clarification
    assert "outgoing activity" in clarification
    assert "measure or time range" not in clarification


def test_net_cash_flow_mode_is_shared_by_the_intent_and_capability_contracts():
    registry = get_registry()
    plan = registry["intents"]["TRANSACTION_ANALYSIS"]["execution_plan"]
    assert "net_cash_flow" in plan["semantic_inputs"]["analysis_mode"]["allowed_values"]
    capability = registry["capabilities"]["banking.transactions.analyze"]
    assert "net_cash_flow" in capability["input_schema"]["properties"]["analysis_mode"]["enum"]
    assert "net_cash_flow" in capability["output_schema"]["properties"]["analysis_mode"]["enum"]
