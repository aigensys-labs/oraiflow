from __future__ import annotations

from scripts.generate_knowledge import render as render_generated_knowledge
from services.agent_runtime.knowledge_base import (
    article_for_academy_topic,
    knowledge_article,
    knowledge_context_for_query,
    load_knowledge_catalogue,
    retrieve_knowledge,
)


def test_knowledge_catalogue_has_unique_articles_categories_and_valid_relationships():
    catalogue = load_knowledge_catalogue()
    category_ids = [item["category_id"] for item in catalogue["categories"]]
    article_ids = [item["article_id"] for item in catalogue["articles"]]
    assert len(category_ids) == len(set(category_ids))
    assert len(article_ids) == len(set(article_ids))
    assert len(article_ids) >= 8
    for category in catalogue["categories"]:
        assert category["article_ids"]
        assert set(category["article_ids"]).issubset(article_ids)
    for article in catalogue["articles"]:
        assert article["chat_summary"]
        assert article["follow_up_questions"]
        assert article["sections"]
        assert all(section.get("heading") for section in article["sections"])


def test_academy_topics_resolve_to_the_shared_knowledge_article_source():
    article = article_for_academy_topic("LOAN_REPAYMENTS_AND_APR")
    assert article is not None
    assert article["article_id"] == "principal-interest-and-apr"
    assert article["chat_summary"]
    assert knowledge_article("principal-interest-and-apr") == article


def test_retrieval_finds_relevant_authored_sections_and_returns_stable_internal_links():
    apr = retrieve_knowledge("Why can APR differ from the stated interest rate?")
    assert apr
    assert apr[0]["article_id"] == "principal-interest-and-apr"
    assert apr[0]["url"] == "/?workspace=Knowledge&article=principal-interest-and-apr"

    cash_flow = retrieve_knowledge(
        "How do I plan bill timing and irregular income in my cash flow?"
    )
    assert cash_flow
    assert cash_flow[0]["article_id"] == "budgeting-and-cash-flow"


def test_retrieval_is_bounded_and_does_not_inject_knowledge_for_unrelated_financial_commands():
    assert retrieve_knowledge("send 50 EUR to Lucas from everyday") == []
    context = knowledge_context_for_query(
        "Explain APR and total borrowing costs", limit=2, max_chars=500
    )
    assert 0 < len(context) <= 2
    assert sum(len(item["content"]) for item in context) <= 500


def test_generated_browser_catalogue_matches_the_authored_source():
    from pathlib import Path

    generated = Path("apps/web/src/generated/knowledge.js").read_text(encoding="utf-8")
    assert generated == render_generated_knowledge()


def test_every_curated_follow_up_question_resolves_to_its_owning_academy_topic():
    from services.agent_runtime.academy import (
        academy_topic_matches,
        academy_direct_guidance_for_request,
    )

    articles = load_knowledge_catalogue()["articles"]
    assert all(article.get("topic_id") for article in articles)
    for article in articles:
        for question in article.get("follow_up_questions", []):
            matches = academy_topic_matches(question, limit=3)
            assert matches, question
            assert matches[0][0]["topic_id"] == article["topic_id"], question
            answer = academy_direct_guidance_for_request(question)
            if "my " in question.casefold() or "our " in question.casefold():
                from services.agent_runtime.academy import academy_personal_snapshot_intent

                assert (
                    answer is None
                )  # Personal-data follow-ups must use the authenticated read path.
                assert academy_personal_snapshot_intent(question), question
            else:
                assert answer, question


def test_academy_does_not_repeat_the_same_curated_follow_up_question():
    from services.agent_runtime.academy import academy_catalogue_explanation

    question = "How can I plan around irregular income?"
    answer = academy_catalogue_explanation(question)
    assert answer and question not in answer
    assert "How do I separate essential and flexible spending?" in answer


def test_academy_offers_a_knowledge_link_only_for_an_explicit_deep_dive_request():
    from services.agent_runtime.academy import academy_catalogue_explanation

    concise = academy_catalogue_explanation("What is APR?")
    detailed = academy_catalogue_explanation("Give me a detailed guide to APR")

    assert concise and "/?workspace=Knowledge&article=" not in concise
    assert detailed and "[Read more in Knowledge: Principal, interest and APR]" in detailed
    assert "/?workspace=Knowledge&article=principal-interest-and-apr" in detailed


def test_every_academy_article_summary_stays_concise_when_rendered_for_chat():
    from services.agent_runtime.academy import academy_catalogue_explanation

    for article in load_knowledge_catalogue()["articles"]:
        answer = academy_catalogue_explanation(
            article["chat_summary"],
            topic_ids=[article["topic_id"]],
        )
        assert answer, article["article_id"]
        assert len(answer.split()) <= 105, article["article_id"]


def test_emergency_fund_follow_up_resolves_to_specific_authored_guidance():
    from services.agent_runtime.academy import academy_direct_guidance_for_request

    answer = academy_direct_guidance_for_request("How do I choose an emergency-fund target?")
    assert answer
    assert "essential monthly costs" in answer
    assert "coverage period" in answer
    assert "build gradually" in answer


def test_transaction_categorization_follow_up_explains_the_actual_recorded_label_model():
    from services.agent_runtime.academy import academy_direct_guidance_for_request

    answer = academy_direct_guidance_for_request("How does ORAIflow categorize spending?")
    assert answer
    assert "recorded category label" in answer
    assert "does not currently run a machine-learning classifier" in answer


def test_accepted_education_follow_up_returns_the_matching_authored_knowledge_section():
    from services.agent_runtime.knowledge_base import knowledge_follow_up_answer

    answer = knowledge_follow_up_answer(
        "borrowing-and-affordability",
        "How can I stress-test a monthly repayment?",
    )
    assert answer
    assert "essential bills" in answer
    assert "income" in answer
    assert "unexpected expense" in answer


def test_academy_chat_offer_is_contextual_not_a_standalone_curated_question():
    from services.agent_runtime.academy import (
        academy_catalogue_explanation,
        academy_follow_up_for_request,
    )

    question = "Explain borrowing and leverage in plain language. How does taking another loan affect my recorded Financial Health badge?"
    from services.agent_runtime.academy import academy_topic_ids_for_personal_request

    topic_ids = academy_topic_ids_for_personal_request(question)
    answer = academy_catalogue_explanation(
        question,
        topic_ids=topic_ids,
        require_customer_explanation=True,
    )
    follow_up = academy_follow_up_for_request(
        question,
        topic_ids=topic_ids,
        require_customer_explanation=True,
    )
    assert follow_up is not None
    assert "Would you like me to walk you through a simple stress test?" in answer
    assert follow_up["question"] == "How can I stress-test a monthly repayment?"
    assert "\n\nHow can I stress-test a monthly repayment?" not in answer


def test_education_follow_up_offer_can_be_recovered_from_visible_assistant_text():
    from services.agent_runtime.academy import (
        academy_catalogue_explanation,
        academy_follow_up_from_offer_text,
        academy_topic_ids_for_personal_request,
    )

    question = (
        "Explain borrowing and leverage in plain language. "
        "How does taking another loan affect my recorded Financial Health badge?"
    )
    topic_ids = academy_topic_ids_for_personal_request(question)
    answer = academy_catalogue_explanation(
        question,
        topic_ids=topic_ids,
        require_customer_explanation=True,
    )
    recovered = academy_follow_up_from_offer_text(answer)
    assert recovered is not None
    assert recovered["article_id"] == "borrowing-and-affordability"
    assert recovered["question"] == "How can I stress-test a monthly repayment?"
    assert "Would you like me to walk you through a simple stress test?" in answer


def test_education_follow_up_requires_the_immediately_preceding_assistant_offer():
    from services.agent_runtime.academy import (
        academy_catalogue_explanation,
        academy_follow_up_from_transcript,
        academy_topic_ids_for_personal_request,
    )

    question = (
        "Explain borrowing and leverage in plain language. "
        "How does taking another loan affect my recorded Financial Health badge?"
    )
    topic_ids = academy_topic_ids_for_personal_request(question)
    offer = academy_catalogue_explanation(
        question,
        topic_ids=topic_ids,
        require_customer_explanation=True,
    )
    immediate = [
        {"role": "user", "content": question},
        {"role": "assistant", "content": offer},
        {"role": "user", "content": "yes"},
    ]
    recovered = academy_follow_up_from_transcript(immediate)
    assert recovered is not None
    assert recovered["article_id"] == "borrowing-and-affordability"

    stale = [
        {"role": "user", "content": question},
        {"role": "assistant", "content": offer},
        {"role": "user", "content": "What is the APR on my loan?"},
        {
            "role": "assistant",
            "content": "The recorded annual rate is 6.90%; a verified APR is unavailable.",
        },
        {"role": "user", "content": "yes"},
    ]
    assert academy_follow_up_from_transcript(stale) is None
