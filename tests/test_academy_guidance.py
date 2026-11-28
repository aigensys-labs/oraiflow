from services.agent_runtime.academy import (
    academy_personal_snapshot_intent,
    render_loan_schedule_explanation,
)


def test_personal_loan_schedule_academy_topic_requires_registered_loan_read():
    question = (
        "Walk me through my illustrative loan repayment schedule. "
        "Explain the difference between principal, interest and APR."
    )
    assert academy_personal_snapshot_intent(question) == "LOAN_INFORMATION"


def test_loan_schedule_explanation_uses_verified_schedule_and_distinguishes_rate_from_apr():
    result = {
        "loan_id": "loan-demo-001",
        "product_name": "Illustrative personal loan",
        "principal_minor": 500000,
        "outstanding_principal_minor": 500000,
        "currency": "EUR",
        "annual_interest_rate_bps": 690,
        "term_months": 24,
        "monthly_payment_minor": 22373,
        "total_interest_minor": 36952,
        "total_repayment_minor": 536952,
        "first_due_date": "2026-12-23",
        "status": "ILLUSTRATIVE",
        "demo_only": True,
        "payment_tracking": "NOT_TRACKED",
        "installments": [
            {
                "installment_number": 1,
                "due_date": "2026-12-23",
                "payment_minor": 22373,
                "principal_minor": 19500,
                "interest_minor": 2873,
                "status": "ILLUSTRATIVE",
            },
            {
                "installment_number": 2,
                "due_date": "2027-01-23",
                "payment_minor": 22373,
                "principal_minor": 19612,
                "interest_minor": 2761,
                "status": "ILLUSTRATIVE",
            },
            {
                "installment_number": 3,
                "due_date": "2027-02-23",
                "payment_minor": 22373,
                "principal_minor": 19725,
                "interest_minor": 2648,
                "status": "ILLUSTRATIVE",
            },
            {
                "installment_number": 4,
                "due_date": "2027-03-23",
                "payment_minor": 22373,
                "principal_minor": 19839,
                "interest_minor": 2534,
                "status": "ILLUSTRATIVE",
            },
        ],
    }
    answer = render_loan_schedule_explanation(
        result, "Show my repayment schedule and explain each instalment"
    )
    assert "EUR 5,000.00 original" in answer
    assert "EUR 5,000.00 outstanding" in answer
    assert "First illustrative instalments" in answer
    assert "EUR 195.00" in answer
    assert "EUR 28.73" in answer
    assert "recorded annual rate is 6.90%, not APR" in answer
    assert "Principal is the amount borrowed" in answer
    assert "Interest is the cost of borrowing" in answer
    assert "First illustrative instalments:" in answer
    assert "|" not in answer
    assert "This schedule is illustrative" in answer
    assert "\n\nThis schedule is illustrative" in answer
    assert "payment completion is not tracked" in answer
    assert len(answer.split()) < 130


def test_loan_overview_stays_compact_unless_customer_explicitly_requests_schedule():
    data = {
        "product_name": "Illustrative loan",
        "currency": "EUR",
        "principal_minor": 500000,
        "outstanding_principal_minor": 420000,
        "monthly_payment_minor": 22373,
        "annual_interest_rate_bps": 690,
        "term_months": 24,
        "total_interest_minor": 36952,
        "total_repayment_minor": 536952,
        "demo_only": True,
        "payment_tracking": "NOT_TRACKED",
        "installments": [
            {
                "installment_number": 1,
                "due_date": "2026-12-23",
                "payment_minor": 22373,
                "principal_minor": 19500,
                "interest_minor": 2873,
            }
        ],
    }
    answer = render_loan_schedule_explanation(data, "What are my loan terms?")
    assert len(answer.split()) < 110
    assert "First illustrative instalments" not in answer
    assert "no fee breakdown is recorded" in answer
    assert "not APR" in answer
    assert "Principal is the amount borrowed" in answer
    assert "|" not in answer


def test_loan_schedule_explanation_does_not_invent_missing_loan_record():
    answer = render_loan_schedule_explanation({})
    assert "couldn't find an illustrative loan record" in answer
    assert "I won't invent loan terms" in answer


def test_general_monthly_cash_flow_request_uses_fast_registry_topic_guidance():
    from services.agent_runtime.academy import academy_direct_guidance_for_request

    question = "Help me understand my monthly cash flow and how to leave enough room for bills, savings and loan instalments."
    answer = academy_direct_guidance_for_request(question)
    assert answer
    assert "Cash flow is about timing" in answer
    assert "essentials" in answer
    assert "buffer" in answer
    assert len(answer.split()) < 100


def test_scoring_profile_request_uses_credit_score_education_without_claiming_bureau_access():
    from services.agent_runtime.academy import academy_direct_guidance_for_request

    answer = academy_direct_guidance_for_request("Is my current scoring profile good enough?")

    assert answer
    assert "does not read a credit-bureau report" in answer
    assert "credit-history information" in answer
    assert len(answer.split()) < 100


def test_current_scoring_wording_routes_to_credit_score_education_without_bureau_claims():
    from services.agent_runtime.academy import academy_direct_guidance_for_request

    answer = academy_direct_guidance_for_request("What is my current scoring?")

    assert answer
    assert "does not read a credit-bureau report" in answer
    assert "credit score" in answer.casefold()


def test_savings_purpose_starter_prompt_uses_catalogue_direct_education():
    from services.agent_runtime.academy import academy_direct_guidance_for_request

    question = (
        "Help me understand what my savings account is good for and how to balance "
        "savings with money I need for everyday expenses."
    )
    answer = academy_direct_guidance_for_request(question)
    assert answer
    assert "Savings can give money a purpose" in answer
    assert "accessible for near-term bills" in answer
    assert "fees, access rules" in answer
    assert len(answer.split()) < 100


def test_spending_category_question_is_not_preempted_by_general_cash_flow_education():
    from services.agent_runtime.academy import academy_direct_guidance_for_request

    assert academy_direct_guidance_for_request("do I have any spendings on transport?") is None


def test_general_cash_flow_education_still_uses_catalogue_direct_guidance():
    from services.agent_runtime.academy import academy_direct_guidance_for_request

    answer = academy_direct_guidance_for_request(
        "Please explain budgeting and cash flow, including how I can plan bills and savings."
    )
    assert answer
    assert "Cash flow is about timing" in answer
    assert len(answer.split()) < 100


def test_academy_accepts_yes_please_as_confirmation_of_the_immediately_preceding_offer():
    from types import SimpleNamespace
    from services.agent_runtime.academy import (
        academy_follow_up_from_transcript,
        academy_is_affirmative_confirmation,
    )

    offered = SimpleNamespace(
        type="ai",
        content=(
            "Cash flow is about timing as well as totals. "
            "Would you like a practical next step? How can I plan around irregular income?"
        ),
    )
    reply = SimpleNamespace(type="human", content="yes please")
    follow_up = academy_follow_up_from_transcript([offered, reply])

    assert follow_up is not None
    assert follow_up["article_id"] == "budgeting-and-cash-flow"
    assert follow_up["question"] == "How can I plan around irregular income?"
    assert academy_is_affirmative_confirmation("yes please")
    assert academy_is_affirmative_confirmation("Yes, please!")
    assert academy_is_affirmative_confirmation("sure please")
    assert academy_is_affirmative_confirmation("ok")
    assert academy_is_affirmative_confirmation("alright")
    assert not academy_is_affirmative_confirmation("sure, but tell me about loans instead")
    assert not academy_is_affirmative_confirmation("yes, tell me about loans instead")
    assert not academy_is_affirmative_confirmation("no thanks")


def test_academy_pending_follow_up_always_has_a_stable_required_task_id():
    from services.agent_runtime.academy import academy_pending_task_context
    from shared.pending_task import PendingTaskContext

    follow_up = {
        "article_id": "borrowing",
        "question": "How can I stress-test a monthly repayment?",
    }
    first = academy_pending_task_context(
        follow_up,
        stage="AWAITING_FOLLOW_UP_CONFIRMATION",
        source_message_id="academy-message-1",
    )
    retry = academy_pending_task_context(
        follow_up,
        stage="AWAITING_FOLLOW_UP_CONFIRMATION",
        source_message_id="academy-message-1",
    )

    assert isinstance(first, PendingTaskContext)
    assert first.task_id
    assert first.task_id == retry.task_id
    assert first.domain == "education"
    assert first.intent_id == "ACADEMY_EDUCATION"
    assert first.source_message_id == "academy-message-1"
