"""Registry-backed Academy topic semantics and customer education.

This module owns topic matching and educational copy assembly. It does not
make authorization decisions or perform financial-data reads; personal topics
only declare which registered intent the Agent Runtime must execute.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from shared.contracts.registry import get_registry
from services.agent_runtime.intent_contracts import discover_intent_candidates
from services.agent_runtime.knowledge_base import (
    article_for_academy_topic,
    articles_for_academy_topic,
    load_knowledge_catalogue,
)
from services.agent_runtime.message_content import message_content_to_text
from shared.pending_task import PendingTaskContext, latest_pending_task, message_type, message_value
from shared.conversation_resolution import (
    ConversationContextCandidate,
    binary_confirmation_strategy,
    resolve_conversation_context,
)


def academy_pending_task_context(
    follow_up: dict[str, str],
    *,
    stage: str,
    status: str = "ACTIVE",
    source_message_id: str | None = None,
) -> PendingTaskContext:
    """Build a fully identified education continuation owned by one response.

    Message identity makes retries/re-serialization stable. A generated fallback
    is used only when a caller has not yet assigned the assistant message ID.
    """
    source_id = str(source_message_id or f"education-{uuid.uuid4().hex}")
    task_id = f"education-{uuid.uuid5(uuid.NAMESPACE_URL, source_id).hex}"
    return PendingTaskContext(
        task_id=task_id,
        domain="education",
        interaction_kind="offer",
        intent_id="ACADEMY_EDUCATION",
        stage=stage,
        status=status,
        source_message_id=source_id,
        state=dict(follow_up or {}),
    )


def academy_topic_catalogue() -> dict[str, dict[str, Any]]:
    """Return the registry-backed Academy topic catalogue keyed by stable ID."""
    topics = get_registry().get("application_policy", {}).get("academy_topics", [])
    catalogue = {str(topic.get("topic_id")): topic for topic in topics if topic.get("topic_id")}
    # Stable aliases preserve older model responses while the shared catalogue
    # uses the current Academy topic IDs.
    if "SAVINGS_WITH_PURPOSE" in catalogue:
        catalogue["SAVINGS_ACCOUNT_BASICS"] = catalogue["SAVINGS_WITH_PURPOSE"]
    if "LOAN_REPAYMENTS_AND_APR" in catalogue:
        catalogue["LOAN_ACCOUNT_BASICS"] = catalogue["LOAN_REPAYMENTS_AND_APR"]
        catalogue["LOAN_REPAYMENT"] = catalogue["LOAN_REPAYMENTS_AND_APR"]
    catalogue["SAVED_BENEFICIARIES"] = {
        "topic_id": "SAVED_BENEFICIARIES",
        "title": "Saved beneficiaries",
        "description": "Saved contacts that can be selected as transfer recipients.",
    }
    return catalogue


def _normalised_topic_text(value: str) -> str:
    """Normalize ordinary plural variants without broad stemming or fuzzy guessing."""
    tokens = re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold()).split()
    normalized: list[str] = []
    for token in tokens:
        if len(token) > 4 and token.endswith("ies"):
            token = token[:-3] + "y"
        elif len(token) > 4 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
            token = token[:-1]
        normalized.append(token)
    return " ".join(normalized)


def academy_topic_matches(text: str, *, limit: int = 3) -> list[tuple[dict[str, Any], int]]:
    """Rank Academy topics using the shared catalogue's semantic vocabulary.

    Exact catalogue phrases carry more weight than isolated word overlap. The
    result is a topic hint, never an authorization or financial-data decision.
    """
    query = _normalised_topic_text(text)
    query_tokens = set(query.split())
    if not query_tokens:
        return []
    scored: list[tuple[dict[str, Any], int]] = []
    for topic in get_registry().get("application_policy", {}).get("academy_topics", []):
        if not isinstance(topic, dict) or not topic.get("topic_id"):
            continue
        score = 0
        seen_terms: set[str] = set()
        for keyword in (
            topic.get("keywords", []) if isinstance(topic.get("keywords", []), list) else []
        ):
            phrase = _normalised_topic_text(str(keyword))
            if not phrase or phrase in seen_terms:
                continue
            seen_terms.add(phrase)
            words = set(phrase.split())
            if f" {phrase} " in f" {query} ":
                score += 4 if len(words) > 1 else 2
            elif words and words.issubset(query_tokens):
                score += 1
        title = _normalised_topic_text(str(topic.get("title", "")))
        if title and title in query:
            score += 2
        title_words = title.split()
        title_phrases = [
            " ".join(title_words[index : index + 2]) for index in range(len(title_words) - 1)
        ]
        if any(phrase and f" {phrase} " in f" {query} " for phrase in title_phrases):
            score += 3
        # Curated follow-up questions are controlled continuation prompts.
        # An exact selected question should resolve back to its owning topic,
        # even when several articles share one Academy topic.
        for article in articles_for_academy_topic(str(topic.get("topic_id", ""))):
            if any(
                (follow_up_phrase := _normalised_topic_text(str(follow_up)))
                and follow_up_phrase in query
                for follow_up in article.get("follow_up_questions", [])
            ):
                score += 12
                break
        if score >= 2:
            scored.append((topic, score))
    # Python's stable sort preserves the explicit catalogue order on equal scores.
    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[: max(1, int(limit))]


def academy_topic_ids_for_personal_request(text: str, *, limit: int = 2) -> list[str]:
    """Select closely related authored topics to accompany a verified personal read."""
    ranked = academy_topic_matches(text, limit=8)
    if not ranked:
        return []
    best_score = ranked[0][1]
    selected = [
        str(topic.get("topic_id", ""))
        for topic, score in ranked
        if score >= max(2, best_score - 2) and topic.get("topic_id")
    ]
    # The personal snapshot renderer already explains the selected indicator.
    # When a more specific educational topic is also relevant, omit the generic
    # snapshot topic from the Knowledge composition to avoid repeating the same
    # definition and caveats a second time.
    personal_intent = academy_personal_snapshot_intent(text)
    if personal_intent and len(selected) > 1:
        personal_topic_ids = {
            str(topic.get("topic_id", ""))
            for topic in academy_topic_catalogue().values()
            if topic.get("personal_snapshot_topic") is True
            and str(topic.get("personal_data_intent_id", "")) == personal_intent
        }
        specific_topics = [topic_id for topic_id in selected if topic_id not in personal_topic_ids]
        if specific_topics:
            selected = specific_topics
    return selected[: max(1, min(int(limit), 3))]


def _topic_query_relevant(text: str, topic: dict[str, Any]) -> bool:
    topic_id = str(topic.get("topic_id", ""))
    return any(
        str(item.get("topic_id", "")) == topic_id
        for item, _score in academy_topic_matches(text, limit=6)
    )


def _topic_has_local_personal_reference(text: str, topic: dict[str, Any]) -> bool:
    """Require an ownership marker close to a personal-data topic reference.

    A generic ``my`` elsewhere in a budgeting question must not trigger a
    Financial Health or loan-account read. The marker must be locally connected
    to a keyword/title belonging to the topic that declares the read.
    """
    words = _normalised_topic_text(text).split()
    owner_terms = (
        get_registry()
        .get("application_policy", {})
        .get(
            "academy_personal_reference_terms",
            ["my", "mine", "our", "ours", "current", "recorded", "personal"],
        )
    )
    owner_positions = {
        index
        for index, word in enumerate(words)
        if word
        in {token for term in owner_terms for token in _normalised_topic_text(str(term)).split()}
    }
    if not owner_positions:
        return False

    topic_terms = [str(topic.get("title", "")), *[str(item) for item in topic.get("keywords", [])]]
    for term in topic_terms:
        term_words = _normalised_topic_text(term).split()
        if not term_words:
            continue
        for start in range(0, len(words) - len(term_words) + 1):
            if words[start : start + len(term_words)] != term_words:
                continue
            end = start + len(term_words) - 1
            if any(
                min(abs(position - start), abs(position - end)) <= 4 for position in owner_positions
            ):
                return True
    return False


def academy_personal_snapshot_intent(text: str, topic_id: str | None = None) -> str | None:
    """Resolve personal-data needs only when ownership refers to that topic.

    Comparative requests can mention several topics (for example a bureau
    score and the ORAIflow badge). All relevant personal-data topics are
    considered, but a possessive pronoun by itself is never enough.
    """
    catalogue = academy_topic_catalogue()
    if topic_id:
        candidates = [catalogue.get(str(topic_id))]
    else:
        ranked = academy_topic_matches(text, limit=8)
        candidates = [topic for topic, _score in ranked]

    registry_intents = get_registry().get("intents", {})
    for topic in candidates:
        if not isinstance(topic, dict) or not _topic_has_local_personal_reference(text, topic):
            continue
        intent_id = str(topic.get("personal_data_intent_id") or "").strip()
        if intent_id in registry_intents:
            return intent_id
    return None


def academy_direct_guidance_for_request(text: str) -> str | None:
    """Return one concise, maintained chat answer for a general learning request.

    Personal-data requests are left to their registered authenticated read path.
    Broad or comparative topics are not expanded into a mini-article in chat;
    long-form material lives in the shared Knowledge catalogue.
    """
    candidates = discover_intent_candidates(text, limit=8)
    if any(
        item.get("intent_id") == "TRANSACTION_ANALYSIS"
        and item.get("match_kind") == "semantic_phrase"
        and int(item.get("score", 0)) >= 1000
        for item in candidates
    ):
        return None

    ranked = academy_topic_matches(text, limit=8)
    if not ranked or academy_personal_snapshot_intent(text):
        return None
    best_score = ranked[0][1]
    selected = [
        topic
        for topic, score in ranked
        if score >= max(2, best_score - 1)
        and str(topic.get("response_policy", "")) == "catalogue_direct"
        and bool(str(topic.get("customer_explanation") or topic.get("description") or "").strip())
    ]
    if not selected:
        return None

    # Only combine two concepts when the customer explicitly asks to compare
    # them. Otherwise answer the strongest matching topic and let the customer
    # choose the next conversational step.
    comparison = bool(
        re.search(
            r"\b(compare|comparison|difference|different|versus|vs\.?|both|between)\b", text, re.I
        )
    )
    selected = selected[:2] if comparison else selected[:1]
    return academy_catalogue_explanation(
        text,
        topic_ids=[str(topic.get("topic_id", "")) for topic in selected],
        require_customer_explanation=False,
    )


_KNOWLEDGE_DEEP_DIVE_REQUEST = re.compile(
    r"\b(?:full\s+(?:guide|article)|detailed\s+(?:guide|explanation|steps)|"
    r"more\s+detail|in[- ]depth|comprehensive\s+guide|worked\s+example|"
    r"step[- ]by[- ]step|more\s+examples|show\s+(?:me\s+)?(?:an?\s+)?example)\b",
    re.IGNORECASE,
)


def _selected_academy_topics(
    text: str,
    *,
    topic_ids: list[str] | None = None,
    require_customer_explanation: bool = False,
) -> list[dict[str, Any]]:
    catalogue = academy_topic_catalogue()
    if topic_ids:
        selected = [catalogue[item] for item in topic_ids if item in catalogue]
    else:
        ranked = academy_topic_matches(text, limit=3)
        if not ranked:
            selected = []
        else:
            best = ranked[0][1]
            comparison = bool(
                re.search(
                    r"\b(compare|comparison|difference|different|versus|vs\.?|both|between)\b",
                    text,
                    re.I,
                )
            )
            selected = [topic for topic, score in ranked if score >= max(2, best - 1)][
                : 2 if comparison else 1
            ]
    if require_customer_explanation:
        selected = [
            topic for topic in selected if str(topic.get("customer_explanation") or "").strip()
        ]
    return selected


def academy_follow_up_for_request(
    text: str,
    *,
    topic_ids: list[str] | None = None,
    require_customer_explanation: bool = False,
) -> dict[str, str] | None:
    """Return one curated, bounded follow-up owned by the selected Knowledge article."""
    selected = _selected_academy_topics(
        text,
        topic_ids=topic_ids,
        require_customer_explanation=require_customer_explanation,
    )
    normalized_request = _normalised_topic_text(text)
    for topic in selected:
        topic_id = str(topic.get("topic_id", ""))
        article = article_for_academy_topic(topic_id, text)
        if not article:
            continue
        for question in article.get("follow_up_questions", []):
            candidate = str(question).strip()
            if candidate and _normalised_topic_text(candidate) not in normalized_request:
                return {
                    "topic_id": topic_id,
                    "article_id": str(article.get("article_id", "")),
                    "question": candidate,
                    "offer": str(article.get("chat_follow_up_offer", "")).strip(),
                }
    return None


def academy_follow_up_from_offer_text(content: str) -> dict[str, str] | None:
    """Recover a curated follow-up from visible assistant text if metadata was lost.

    Only authored offer strings or exact authored follow-up questions qualify;
    arbitrary assistant prose cannot create an education continuation.
    """
    text = str(content or "")
    for article in load_knowledge_catalogue().get("articles", []):
        authored_offer = str(article.get("chat_follow_up_offer", "")).strip()
        questions = [
            str(value).strip()
            for value in article.get("follow_up_questions", [])
            if str(value).strip()
        ]
        selected = next((question for question in questions if question in text), None)
        if authored_offer and authored_offer in text and questions:
            return {
                "topic_id": str(article.get("topic_id", "")),
                "article_id": str(article.get("article_id", "")),
                "question": selected or questions[0],
                "offer": authored_offer,
            }
        if selected and "Would you like" in text:
            return {
                "topic_id": str(article.get("topic_id", "")),
                "article_id": str(article.get("article_id", "")),
                "question": selected,
                "offer": authored_offer,
            }
    return None


def academy_is_affirmative_confirmation(text: str) -> bool:
    """Use the shared binary-resolution strategy for an isolated affirmative."""
    candidate = ConversationContextCandidate(
        context_id="academy-offer-probe",
        profile_id="assistant_offer",
        context_type="assistant_offer",
        owner_message_id="academy-offer-probe",
    )
    decision = binary_confirmation_strategy(text, candidate)
    return bool(decision and decision.action == "ACCEPT_CONTEXT")


def academy_offer_context_from_transcript(
    messages: list[Any] | tuple[Any, ...],
) -> dict[str, Any] | None:
    """Return the immediately preceding authored offer as a generic context candidate."""
    items = list(messages or [])
    latest_human = max(
        (index for index, item in enumerate(items) if message_type(item) == "human"),
        default=-1,
    )
    if latest_human < 0:
        return None
    owner = next(
        (item for item in reversed(items[:latest_human]) if message_type(item) == "ai"), None
    )
    if owner is None:
        return None
    content = message_content_to_text(message_value(owner, "content", ""))
    follow_up = academy_follow_up_from_offer_text(content)
    if not follow_up:
        return None
    owner_id = str(message_value(owner, "id", "") or "").strip()
    if not owner_id:
        owner_id = f"assistant-offer-{uuid.uuid5(uuid.NAMESPACE_URL, content).hex}"
    pending = latest_pending_task(items, domain="education")
    if pending and pending.source_message_id == owner_id:
        context_id = pending.task_id
        follow_up = dict(pending.state or follow_up)
    else:
        context_id = f"offer-{uuid.uuid5(uuid.NAMESPACE_URL, owner_id).hex}"
    return {
        "context_id": context_id,
        "profile_id": "assistant_offer",
        "context_type": "assistant_offer",
        "owner_message_id": owner_id,
        "status": "ACTIVE",
        "payload": dict(follow_up),
    }


def academy_follow_up_from_transcript(
    messages: list[Any] | tuple[Any, ...],
) -> dict[str, str] | None:
    """Resolve only an offer in the immediately preceding assistant message.

    This provides a transport-safe fallback when AG-UI omits custom pending
    task metadata. A stale offer from earlier conversation history must never
    capture an unrelated later "yes".
    """
    items = list(messages or [])
    latest_human = max(
        (index for index, item in enumerate(items) if message_type(item) == "human"),
        default=len(items),
    )
    for item in reversed(items[:latest_human]):
        if message_type(item) != "ai":
            continue
        content = message_content_to_text(message_value(item, "content", ""))
        if not content.strip():
            continue
        return academy_follow_up_from_offer_text(content)
    return None


def academy_follow_up_offer(follow_up: dict[str, str] | None) -> str | None:
    """Turn an authored follow-up question into a contextual consent-based offer."""
    if not isinstance(follow_up, dict):
        return None
    authored_offer = str(follow_up.get("offer", "")).strip()
    if authored_offer:
        return authored_offer
    question = str(follow_up.get("question", "")).strip()
    if not question:
        return None
    return f"Would you like a practical next step? {question}"


def academy_catalogue_explanation(
    text: str,
    *,
    topic_ids: list[str] | None = None,
    require_customer_explanation: bool = False,
) -> str | None:
    """Render concise chat guidance, then offer a controlled optional continuation."""
    selected = _selected_academy_topics(
        text,
        topic_ids=topic_ids,
        require_customer_explanation=require_customer_explanation,
    )
    if not selected:
        return None

    answers: list[str] = []
    primary_article: dict[str, Any] | None = None
    for topic in selected:
        topic_id = str(topic.get("topic_id", ""))
        article = article_for_academy_topic(topic_id, text)
        if primary_article is None and article:
            primary_article = article
        concise = str(
            (article or {}).get("chat_summary")
            or topic.get("customer_explanation")
            or topic.get("description")
            or ""
        ).strip()
        if concise:
            answers.append(concise)
    if not answers:
        return None

    message = " ".join(answers)
    follow_up = academy_follow_up_for_request(
        text,
        topic_ids=[str(topic.get("topic_id", "")) for topic in selected],
        require_customer_explanation=require_customer_explanation,
    )
    offer = academy_follow_up_offer(follow_up)
    if offer:
        message += f"\n\n{offer}"
    if primary_article and _KNOWLEDGE_DEEP_DIVE_REQUEST.search(str(text or "")):
        article_id = str(primary_article.get("article_id", ""))
        if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", article_id):
            message += (
                f"\n\n[Read more in Knowledge: {primary_article.get('title', 'Knowledge article')}]"
                f"(/?workspace=Knowledge&article={article_id})"
            )
    return message


def _format_ratio_bps(value: Any) -> str:
    from decimal import Decimal

    if isinstance(value, bool) or not isinstance(value, int):
        return "not calculable from the recorded snapshot"
    return f"{Decimal(value) / Decimal(100):.2f}%"


def _format_minor_for_health(value: Any, currency: str) -> str:
    from decimal import Decimal

    if isinstance(value, bool) or not isinstance(value, int):
        return "unavailable"
    return f"{currency} {Decimal(value) / Decimal(100):,.2f}"


def render_financial_health_explanation(data: dict[str, Any], customer_text: str) -> str:
    """Explain a validated recorded-health snapshot in a concise chat response.

    The normal path surfaces the status and two ratios. A fuller balance
    breakdown is included only when the customer explicitly asks for detail.
    Currency positions remain separate and the coverage caveat is never omitted.
    """
    positions = data.get("positions") if isinstance(data, dict) else None
    if not isinstance(positions, list) or not positions:
        return (
            "I couldn't calculate a same-currency Financial Health view from the available records. "
            "I won't estimate missing values or combine currencies. This snapshot is not a credit score."
        )

    status_labels = {
        "LOW_LEVERAGE": "Excellent",
        "MODERATE_LEVERAGE": "Good",
        "ELEVATED_LEVERAGE": "Needs attention",
        "HIGH_LEVERAGE": "Warning",
        "LIABILITIES_MATCH_ASSETS": "Warning",
        "LIABILITIES_EXCEED_ASSETS": "Warning",
        "INSUFFICIENT_DATA": "Not enough recorded data",
    }
    detailed = bool(
        re.search(
            r"\b(?:breakdown|in detail|detailed|show all|all figures|how is it calculated|walk me through)\b",
            customer_text or "",
            re.I,
        )
    )
    snapshots: list[str] = []
    for position in positions[:2]:
        if not isinstance(position, dict):
            continue
        currency = str(position.get("currency", "")).upper()
        if len(currency) != 3 or not currency.isalpha():
            continue
        status = str(position.get("status") or "INSUFFICIENT_DATA")
        loans = _format_minor_for_health(position.get("loan_liabilities_minor"), currency)
        liabilities = _format_minor_for_health(
            position.get("total_recorded_liabilities_minor"), currency
        )
        assets = _format_minor_for_health(position.get("recorded_deposit_assets_minor"), currency)
        equity = _format_minor_for_health(position.get("recorded_equity_minor"), currency)
        loan_equity = _format_ratio_bps(position.get("loan_to_equity_bps"))
        debt_assets = _format_ratio_bps(position.get("debt_to_assets_bps"))
        line = (
            f"{currency}: {status_labels.get(status, 'recorded status unavailable')}; "
            f"loans {loans}; loans / equity {loan_equity}; liabilities / deposits {debt_assets}."
        )
        if detailed:
            line += f" Recorded liabilities {liabilities}, deposits {assets} and equity {equity}."
        snapshots.append(line)
    if not snapshots:
        return "I couldn't validate a same-currency position, so I won't estimate your Financial Health ratios."

    answer = f"Your recorded ORAIflow Financial Health badge: {' '.join(snapshots)}"
    answer += (
        " It covers recorded ORAIflow deposits and registered loan principal only—not external assets or income. "
        "This snapshot cannot show a trend or repayment affordability."
    )
    if re.search(
        r"\b(credit score|credit scores|credit report|bureau)\b", customer_text or "", re.I
    ):
        answer += " A bureau score uses credit-history information; this indicator is not one."
    else:
        answer += " It is not a credit score."
    return answer


def render_personal_financial_health_response(data: dict[str, Any], customer_text: str) -> str:
    """Compose a verified customer snapshot with the relevant authored explanation.

    The authenticated read remains the sole source of personal figures. Knowledge
    contributes definitions and general cause/effect guidance; it never supplies
    or alters customer-specific values.
    """
    snapshot = render_financial_health_explanation(data, customer_text)
    topic_ids = academy_topic_ids_for_personal_request(customer_text, limit=2)
    education = academy_catalogue_explanation(
        customer_text,
        topic_ids=topic_ids,
        require_customer_explanation=True,
    )
    if not education:
        return snapshot
    return f"{snapshot}\n\n{education}"


def _money_from_minor(value: Any, currency: str) -> str:
    """Format a validated integer minor-unit amount without float arithmetic."""
    from decimal import Decimal

    if isinstance(value, bool) or not isinstance(value, int):
        return "Unavailable"
    amount = Decimal(value) / Decimal(100)
    return f"{currency} {amount:,.2f}"


def render_loan_schedule_explanation(data: dict[str, Any], customer_text: str = "") -> str:
    """Render verified loan facts and a readable, non-tabular illustrative schedule.

    The schedule is expressed as short lines rather than a Markdown table so
    disclaimers and conversational follow-ups cannot be absorbed into table rows
    by clients with different Markdown support.
    """
    if not isinstance(data, dict) or not data:
        return "I couldn't find an illustrative loan record. I can still explain principal, interest or APR generally, but I won't invent loan terms or dates."
    currency = str(data.get("currency") or "").upper()
    if not re.fullmatch(r"[A-Z]{3}", currency):
        return "I retrieved a loan record, but its currency could not be validated, so I won't display calculated amounts."

    name = str(data.get("product_name") or "Illustrative loan")
    principal = _money_from_minor(data.get("principal_minor"), currency)
    outstanding = _money_from_minor(data.get("outstanding_principal_minor"), currency)
    monthly = _money_from_minor(data.get("monthly_payment_minor"), currency)
    total_interest = _money_from_minor(data.get("total_interest_minor"), currency)
    total_repayment = _money_from_minor(data.get("total_repayment_minor"), currency)
    term = (
        data.get("term_months")
        if isinstance(data.get("term_months"), int)
        and not isinstance(data.get("term_months"), bool)
        else None
    )
    rate_bps = data.get("annual_interest_rate_bps")
    if isinstance(rate_bps, int) and not isinstance(rate_bps, bool):
        from decimal import Decimal

        annual_rate = f"{Decimal(rate_bps) / Decimal(100):.2f}%"
    else:
        annual_rate = "not provided"

    is_schedule_request = bool(
        re.search(
            r"\b(schedule|instalments?|installments?|repayment table|payment breakdown|month by month|each payment)\b",
            customer_text or "",
            re.I,
        )
    )
    term_text = f"{term} months" if term else "term not provided"
    answer = (
        f"{name}: {principal} original, {outstanding} outstanding over {term_text}. "
        f"Scheduled instalment {monthly}; total interest {total_interest}; total repayment {total_repayment}."
    )
    answer += (
        "\n\nPrincipal is the amount borrowed; the principal part of an instalment reduces what remains outstanding. "
        "Interest is the cost of borrowing for that period. APR expresses the annualised total cost of credit, "
        "including relevant mandatory fees. "
        f"The recorded annual rate is {annual_rate}, not APR; no fee breakdown is recorded, so a verified APR is unavailable."
    )

    if is_schedule_request:
        installments = (
            data.get("installments") if isinstance(data.get("installments"), list) else []
        )
        rows: list[str] = []
        for item in installments[:3]:
            if not isinstance(item, dict):
                continue
            number = item.get("installment_number")
            date = str(item.get("due_date") or "date unavailable")
            payment = _money_from_minor(item.get("payment_minor"), currency)
            principal_part = _money_from_minor(item.get("principal_minor"), currency)
            interest_part = _money_from_minor(item.get("interest_minor"), currency)
            rows.append(
                f"{number if isinstance(number, int) else '—'}. {date}: {payment} total "
                f"({principal_part} principal + {interest_part} interest)"
            )
        if rows:
            answer += "\n\nFirst illustrative instalments:\n" + "\n".join(rows)

    if data.get("demo_only") is True or data.get("payment_tracking") == "NOT_TRACKED":
        answer += "\n\nThis schedule is illustrative; payment completion is not tracked."
    elif data.get("payment_tracking") not in {"TRACKED", "PARTIAL"}:
        answer += "\n\nPayment tracking status is not available."
    return answer
