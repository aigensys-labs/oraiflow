"""Conformance tests for registry-owned financial language concepts."""

from types import SimpleNamespace

import pytest

from services.agent_runtime.intent_contracts import discover_intent_candidates
from services.agent_runtime.task_interpretation import (
    safe_transaction_analysis_assessment,
)
from services.agent_runtime.task_planner import plan_interpreted_task
from services.agent_runtime.task_interpretation import build_assessment_prompt
from shared.contracts.registry import (
    get_registry,
    match_semantic_concepts,
    semantic_concept_slot_conflicts,
    validate_registry_consistency,
)


def _human(text: str) -> SimpleNamespace:
    return SimpleNamespace(type="human", id="concept-test-turn", content=text)


def _transaction_plan(text: str) -> dict:
    candidates = discover_intent_candidates(text, limit=8)
    assessment = safe_transaction_analysis_assessment(text, candidates)
    assert assessment is not None, text
    assert len(assessment.tasks) == 1
    planned = plan_interpreted_task(
        assessment.tasks[0],
        sources={"current_turn": text, "conversation": text},
        messages=[_human(text)],
        context={},
    )
    assert planned["status"] == "PLANNED", planned
    return planned["arguments"]


@pytest.mark.parametrize(
    "question, expected_period",
    [
        ("What is my salary?", "last_365_days"),
        ("Did I receive any salary?", "last_365_days"),
        ("What was my salary last year?", "last_calendar_year"),
        ("What was my salary over the last 12 months?", "last_365_days"),
        ("Did I receive any salary recently?", "last_30_days"),
        ("Did I get paid recently?", "last_30_days"),
    ],
)
def test_salary_paraphrases_share_the_registered_recurring_income_plan(
    question: str,
    expected_period: str,
) -> None:
    candidates = discover_intent_candidates(question, limit=8)
    transaction = next(item for item in candidates if item["intent_id"] == "TRANSACTION_ANALYSIS")
    assert transaction["match_kind"] == "semantic_concept"
    assert "FINANCIAL_RECURRING_INCOME" in transaction["matched_concepts"] or (
        "FINANCIAL_INCOMING_ACTIVITY" in transaction["matched_concepts"]
    )

    arguments = _transaction_plan(question)
    assert arguments["period"] == expected_period
    assert arguments["flow"] == "inflows"
    if "salary" in question.casefold():
        assert arguments["analysis_mode"] == "recurring_inflows"


@pytest.mark.parametrize(
    "question",
    [
        "Did I transfer money to John recently?",
        "Did I send money to John recently?",
        "I sent money to John recently",
        "I transferred money to John recently",
    ],
)
def test_historical_transfer_synonyms_produce_read_only_plans(
    question: str,
) -> None:
    candidates = discover_intent_candidates(question, limit=8)
    intent_ids = {item["intent_id"] for item in candidates}
    assert "TRANSACTION_ANALYSIS" in intent_ids
    assert "TRANSFER_PREPARATION" not in intent_ids

    arguments = _transaction_plan(question)
    assert arguments["period"] == "last_30_days"
    assert arguments["flow"] == "outflows"
    assert arguments["include_transfers"] is True
    assert arguments["category_query"] == "TRANSFER"
    assert arguments["merchant_query"] == "John"


def test_transfer_and_send_verbs_do_not_become_natural_category_filters() -> None:
    concepts = match_semantic_concepts("Did I transfer money to John recently?")
    assert any(item["concept_id"] == "FINANCIAL_HISTORICAL_TRANSFER" for item in concepts)
    assert (
        get_registry()["intents"]["TRANSACTION_ANALYSIS"]["execution_plan"]["entity_extractors"][
            "category_query"
        ]["canonical_categories"]["TRANSFER"]
        == []
    )


def test_send_and_transfer_synonyms_compile_to_the_same_complete_plan() -> None:
    sent = _transaction_plan("Did I send money to John recently?")
    transferred = _transaction_plan("Did I transfer money to John recently?")
    assert sent == transferred


def test_first_person_past_tense_transfer_is_historical_not_a_new_instruction() -> None:
    sent = _transaction_plan("I sent money to John recently")
    transferred = _transaction_plan("I transferred money to John recently")
    assert sent == transferred
    assert sent["flow"] == "outflows"
    assert sent["include_transfers"] is True
    assert sent["category_query"] == "TRANSFER"
    assert sent["merchant_query"] == "John"


def test_short_financial_nouns_or_verbs_do_not_satisfy_a_complete_concept() -> None:
    for question in ("salary", "my salary", "send", "sent", "transfer", "transferred"):
        concepts = {item["concept_id"] for item in match_semantic_concepts(question)}
        assert "FINANCIAL_RECURRING_INCOME" not in concepts, question
        assert "FINANCIAL_HISTORICAL_TRANSFER" not in concepts, question
        candidates = discover_intent_candidates(question, limit=8)
        assert safe_transaction_analysis_assessment(question, candidates) is None, question


def test_salary_last_calendar_year_keeps_recurring_screen_and_explicit_calendar_period():
    arguments = _transaction_plan("What was my salary last year?")
    assert arguments["analysis_mode"] == "recurring_inflows"
    assert arguments["flow"] == "inflows"
    assert arguments["period"] == "last_calendar_year"
    assert arguments["include_transfers"] is False


def test_salary_specific_language_does_not_depend_on_generic_income_vocabulary_overlap() -> None:
    question = "Did I receive any salary recently?"
    concepts = {item["concept_id"] for item in match_semantic_concepts(question)}
    assert "FINANCIAL_RECURRING_INCOME" in concepts
    assert "FINANCIAL_INCOMING_ACTIVITY" in concepts
    arguments = _transaction_plan(question)
    assert arguments["analysis_mode"] == "recurring_inflows"
    assert arguments["flow"] == "inflows"
    assert arguments["period"] == "last_30_days"


def test_salary_topic_without_a_question_or_temporal_frame_requires_interpretation() -> None:
    question = "My salary"
    candidates = discover_intent_candidates(question, limit=8)
    assert not match_semantic_concepts(question)
    transaction = next(item for item in candidates if item["intent_id"] == "TRANSACTION_ANALYSIS")
    assert transaction["match_kind"] == "keyword_overlap"
    assert transaction["score"] < 1000
    assert safe_transaction_analysis_assessment(question, candidates) is None


@pytest.mark.parametrize(
    "question",
    [
        "How much should I earn?",
        "How much will I get paid?",
        "How much salary should I ask for?",
        "What is salary?",
        "What does income mean?",
    ],
)
def test_future_or_educational_income_questions_are_not_historical_reads(question: str) -> None:
    concepts = {item["concept_id"] for item in match_semantic_concepts(question)}
    assert "FINANCIAL_INCOMING_ACTIVITY" not in concepts
    assert "FINANCIAL_RECURRING_INCOME" not in concepts
    assert (
        safe_transaction_analysis_assessment(
            question, discover_intent_candidates(question, limit=8)
        )
        is None
    )


def test_get_paid_is_incoming_activity_not_a_historical_outgoing_transfer() -> None:
    question = "Did I get paid recently?"
    concepts = match_semantic_concepts(question)
    concept_ids = {item["concept_id"] for item in concepts}
    assert "FINANCIAL_INCOMING_ACTIVITY" in concept_ids
    assert "FINANCIAL_HISTORICAL_TRANSFER" not in concept_ids

    arguments = _transaction_plan(question)
    assert arguments["period"] == "last_30_days"
    assert arguments["flow"] == "inflows"
    assert arguments["include_transfers"] is False


def test_imperative_transfer_remains_a_transfer_preparation_task() -> None:
    question = "Send 100 EUR to Lucas from savings"
    candidates = discover_intent_candidates(question, limit=8)
    intent_ids = {item["intent_id"] for item in candidates}
    assert "TRANSFER_PREPARATION" in intent_ids
    assert "TRANSACTION_ANALYSIS" not in intent_ids


def test_including_transfers_in_spending_is_not_a_historical_transfer_request() -> None:
    question = "How much did I spend including transfers last month?"
    assert not any(
        item["concept_id"] == "FINANCIAL_HISTORICAL_TRANSFER"
        for item in match_semantic_concepts(question)
    )
    arguments = _transaction_plan(question)
    assert arguments["flow"] == "outflows"
    assert arguments["include_transfers"] is True
    assert "category_query" not in arguments


def test_conflicting_income_and_outgoing_transfer_concepts_do_not_fast_path() -> None:
    question = "Did I receive salary and send money?"
    candidates = discover_intent_candidates(question, limit=8)
    assert any(item["intent_id"] == "TRANSACTION_ANALYSIS" for item in candidates)
    assert semantic_concept_slot_conflicts(question, "TRANSACTION_ANALYSIS") == {
        "flow": ("inflows", "outflows")
    }
    assert safe_transaction_analysis_assessment(question, candidates) is None


def test_semantic_concept_routes_are_linked_to_intent_discovery_contracts() -> None:
    registry = get_registry()
    concepts = registry["semantic_concepts"]
    intents = registry["intents"]

    for intent_id, intent in intents.items():
        references = intent.get("semantic_discovery", {}).get("concepts", [])
        assert len(references) == len(set(references))
        for concept_id in references:
            assert concept_id in concepts
            assert intent_id in concepts[concept_id]["routes"]

    for concept_id, concept in concepts.items():
        for intent_id, route in concept["routes"].items():
            assert intent_id in intents
            allowed = intents[intent_id]["execution_plan"]["semantic_inputs"]
            for field_name, value in route.get("slots", {}).items():
                assert value in allowed[field_name]["allowed_values"]


def test_interpreter_candidate_context_includes_matched_semantic_concept_evidence() -> None:
    from services.agent_runtime.intent_contracts import intent_discovery_context

    hints = intent_discovery_context("Did I receive any salary recently?")
    transaction = next(item for item in hints if item["intent_id"] == "TRANSACTION_ANALYSIS")
    concept = next(
        item
        for item in transaction["matched_concept_details"]
        if item["concept_id"] == "FINANCIAL_RECURRING_INCOME"
    )
    assert concept["field_value_hints"]["flow"] == "inflows"
    assert concept["field_value_hints"]["analysis_mode"] == "recurring_inflows"
    assert "salary" in concept["matched_phrases"]


def test_interpreter_prompt_labels_concept_details_as_evidence_not_authority() -> None:
    prompt = build_assessment_prompt(
        intent_candidates=[
            {
                "intent_id": "TRANSACTION_ANALYSIS",
                "matched_concept_details": [
                    {
                        "concept_id": "FINANCIAL_RECURRING_INCOME",
                        "meaning": "Recorded recurring-income pattern",
                        "matched_phrases": ["salary"],
                        "field_value_hints": {"flow": "inflows"},
                    }
                ],
            }
        ],
        catalogue=[],
    )
    assert "advisory semantic evidence" in prompt
    assert "not final slots, tool arguments or execution authority" in prompt


def test_registry_rejects_semantic_concept_route_without_reverse_discovery_reference() -> None:
    import copy

    registry = copy.deepcopy(get_registry())
    registry["intents"]["TRANSACTION_ANALYSIS"]["semantic_discovery"]["concepts"].remove(
        "FINANCIAL_RECURRING_INCOME"
    )
    with pytest.raises(RuntimeError, match="without a reverse discovery reference"):
        validate_registry_consistency(registry)


def test_registry_rejects_overlapping_all_of_groups_that_one_phrase_can_satisfy() -> None:
    import copy

    registry = copy.deepcopy(get_registry())
    groups = registry["semantic_concepts"]["FINANCIAL_INCOMING_ACTIVITY"]["match"]["all_of"]
    groups[1].append("incoming payment")
    with pytest.raises(RuntimeError, match="are not independent"):
        validate_registry_consistency(registry)


def test_registry_rejects_normalized_duplicates_within_a_concept_group() -> None:
    import copy

    registry = copy.deepcopy(get_registry())
    group = registry["semantic_concepts"]["FINANCIAL_RECURRING_INCOME"]["match"]["all_of"][0]
    group.append("SALARY!")
    with pytest.raises(RuntimeError, match="duplicate or empty normalized phrases"):
        validate_registry_consistency(registry)


def test_registry_rejects_a_concept_that_excludes_its_own_required_phrase() -> None:
    import copy

    registry = copy.deepcopy(get_registry())
    registry["semantic_concepts"]["FINANCIAL_RECURRING_INCOME"]["match"]["none_of"].append("salary")
    with pytest.raises(RuntimeError, match="vetoes its own required evidence"):
        validate_registry_consistency(registry)


def test_registry_rejects_non_language_punctuation_only_exclusion_phrases() -> None:
    import copy

    registry = copy.deepcopy(get_registry())
    registry["semantic_concepts"]["FINANCIAL_RECURRING_INCOME"]["match"]["none_of"].append("!!!")
    with pytest.raises(RuntimeError, match="duplicate or empty normalized phrases"):
        validate_registry_consistency(registry)


def test_registry_rejects_an_intent_that_excludes_a_concept_while_also_routing_to_it() -> None:
    import copy

    registry = copy.deepcopy(get_registry())
    registry["intents"]["TRANSACTION_ANALYSIS"]["recognition"]["exclude_concepts"] = [
        "FINANCIAL_RECURRING_INCOME"
    ]
    with pytest.raises(RuntimeError, match="while that concept also routes to the same intent"):
        validate_registry_consistency(registry)


def test_including_transfers_in_spending_is_not_a_transfer_history_concept() -> None:
    question = "How much did I spend including transfers last month?"
    concepts = {item["concept_id"] for item in match_semantic_concepts(question)}
    assert "FINANCIAL_HISTORICAL_TRANSFER" not in concepts


@pytest.mark.parametrize(
    "question",
    [
        "How much will I transfer?",
        "How much am I going to send?",
        "How much should I transfer?",
        "How much can I send?",
    ],
)
def test_future_or_prospective_transfer_questions_are_not_historical_reads(question: str) -> None:
    concepts = {item["concept_id"] for item in match_semantic_concepts(question)}
    assert "FINANCIAL_HISTORICAL_TRANSFER" not in concepts
    assert (
        safe_transaction_analysis_assessment(
            question, discover_intent_candidates(question, limit=8)
        )
        is None
    )
