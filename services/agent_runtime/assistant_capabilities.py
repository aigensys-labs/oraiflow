"""Shared assistant capability catalogue used by API guidance and UI templates."""

from __future__ import annotations

from typing import Any

from shared.contracts.registry import get_registry


def assistant_capability_catalogue() -> list[dict[str, Any]]:
    """Return stable, presentation-safe capability cards from the OCCF registry."""
    items = get_registry().get("application_policy", {}).get("assistant_capabilities", [])
    valid = [item for item in items if isinstance(item, dict) and item.get("capability_id")]
    return sorted(
        valid, key=lambda item: (int(item.get("sort_order", 0)), str(item.get("capability_id")))
    )


def assistant_capability_catalogue_message() -> str:
    """Give a concise, registry-derived overview without dumping capability cards."""
    items = assistant_capability_catalogue()
    titles = [
        str(item.get("title", "")).strip() for item in items if str(item.get("title", "")).strip()
    ]
    # The full cards and examples belong in the UI. Chat should orient the
    # customer, not repeat the entire catalogue in prose.
    grouped = {
        "accounts_portfolio": "accounts and balances",
        "transactions_activity": "transactions and spending",
        "loans_repayments": "loans and repayments",
        "financial_health": "Financial Health",
        "transfers_drafts": "saved contacts and transfer drafts",
        "financial_learning": "financial learning",
        "workspace_guide": "the app's workspaces",
    }
    capabilities = [
        grouped[str(item.get("capability_id", ""))]
        for item in items
        if str(item.get("capability_id", "")) in grouped
    ]
    if not capabilities:
        capabilities = titles[:4]
    overview = ", ".join(capabilities[:-1])
    if len(capabilities) > 1:
        overview += f" and {capabilities[-1]}"
    elif capabilities:
        overview = capabilities[0]
    return (
        f"I can help with {overview}. For personal financial details, I use verified ORAIflow records. "
        "I can prepare an editable transfer draft, but approval and payment submission are separate steps. "
        "What would you like to look at?"
    )


def assistant_capability_help_for_request(text: str) -> str | None:
    """Resolve capability-guide questions through the registered resource intent.

    This is a resource-backed semantic fast path, not a separate phrase parser:
    the canonical candidate discovery reads the OCCF intent's phrases/keywords.
    """
    from services.agent_runtime.intent_contracts import discover_intent_candidates

    for candidate in discover_intent_candidates(text, limit=20):
        if candidate.get("intent_id") != "ASSISTANT_CAPABILITY_HELP":
            continue
        if candidate.get("match_kind") != "semantic_phrase":
            continue
        if int(candidate.get("score", 0)) < int(candidate.get("minimum_score", 1100)):
            continue
        return assistant_capability_catalogue_message()
    return None
