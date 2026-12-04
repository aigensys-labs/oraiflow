from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_workspace_catalogue_documentation_matches_registered_pages():
    registry = json.loads((ROOT / "shared/contracts/registry.json").read_text(encoding="utf-8"))
    documentation = (ROOT / "docs/WORKSPACE-KNOWLEDGE-CATALOGUE.md").read_text(encoding="utf-8")
    pages = registry["application_policy"]["navigation"]["pages"]
    assert "Knowledge" in pages
    assert "Academy" in pages
    for page in pages:
        assert page in documentation


def test_knowledge_and_academy_docs_declare_the_shared_source_and_different_experiences():
    academy = (ROOT / "docs/ACADEMY.md").read_text(encoding="utf-8").casefold()
    knowledge = (ROOT / "docs/KNOWLEDGE.md").read_text(encoding="utf-8").casefold()
    assert "conversation-first" in academy
    assert "curated suggested next question" in academy
    assert "chat_summary" in academy
    assert "browse-first" in knowledge
    assert "shared/knowledge/catalogue.json" in knowledge
    assert "not" in knowledge and "vector database" in knowledge


def test_response_style_document_defines_concise_default_and_relevance_driven_links():
    style = (ROOT / "docs/RESPONSE-STYLE.md").read_text(encoding="utf-8").casefold()
    assert "40–90 words" in style
    assert "do not routinely" in style
    assert "links are optional" in style


def test_workspace_chat_source_documentation_matches_runtime_ownership():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    text = (root / "docs/WORKSPACE-KNOWLEDGE-CATALOGUE.md").read_text(encoding="utf-8")
    assert "services/agent_runtime/workspace_knowledge.py" in text
    assert "scope_policy.py` consumes its short explanatory responses" in text
    assert "at most one material limitation" in text
    assert "scope_policy.py` owns the workspace catalogue" not in text


def test_knowledge_page_is_browse_only_while_academy_remains_the_chat_surface():
    source = (ROOT / "apps/web/src/main.jsx").read_text(encoding="utf-8")
    knowledge_start = source.index("function KnowledgePage")
    academy_start = source.index("function AcademyPage", knowledge_start)
    knowledge_component = source[knowledge_start:academy_start]
    academy_component = source[
        academy_start : source.index("const ASSISTANT_CAPABILITY_ICONS", academy_start)
    ]
    assert "CopilotAssistantPanel" not in knowledge_component
    assert "onAsk" not in knowledge_component
    assert "without entering a chat" in knowledge_component
    assert "CopilotAssistantPanel" in academy_component


def test_assistant_capability_suggestions_use_the_component_owned_request_state():
    source = (ROOT / "apps/web/src/main.jsx").read_text(encoding="utf-8")
    assert "activeSuggestionRequest" not in source
    assert "suggestionRequest={suggestionRequest}" in source


def test_context_resolution_docs_cover_every_registered_profile():
    policy = json.loads(
        (ROOT / "shared/contracts/decision_routing.json").read_text(encoding="utf-8")
    )
    docs = (ROOT / "docs/CONVERSATION-RESOLUTION.md").read_text(encoding="utf-8")
    policy_docs = (ROOT / "docs/DECISION-ROUTING-POLICY.md").read_text(encoding="utf-8")
    profiles = {item["profile_id"] for item in policy["conversation_resolution"]["profiles"]}
    assert profiles
    for profile_id in profiles:
        assert f"`{profile_id}`" in docs
        assert f"`{profile_id}`" in policy_docs
    assert "NEEDS_INTERPRETATION" in docs
    assert "existing structured" in docs.casefold()


def test_public_documentation_registry_version_matches_the_canonical_contract():
    registry = json.loads((ROOT / "shared/contracts/registry.json").read_text(encoding="utf-8"))
    expected = f"`{registry['registry_version']}`"
    for relative_path in (
        "docs/TRANSACTION-ANALYSIS-CAPABILITY.md",
        "docs/INTERPRETATION-ASSESSMENT.md",
        "docs/INTERPRETATION-AND-CONTRACT-FLOW.md",
    ):
        documentation = (ROOT / relative_path).read_text(encoding="utf-8")
        assert expected in documentation, relative_path


def test_public_routing_documentation_matches_the_canonical_policy_revision():
    policy = json.loads(
        (ROOT / "shared/contracts/decision_routing.json").read_text(encoding="utf-8")
    )
    expected = f"revision `{policy['revision']}`"
    for relative_path in (
        "docs/DECISION-ROUTING-POLICY.md",
        "docs/CONVERSATION-RESOLUTION.md",
    ):
        documentation = (ROOT / relative_path).read_text(encoding="utf-8")
        assert expected in documentation, relative_path


def test_public_routing_priority_table_matches_the_canonical_decision_policy():
    policy = json.loads(
        (ROOT / "shared/contracts/decision_routing.json").read_text(encoding="utf-8")
    )
    documentation = (ROOT / "docs/INTERPRETATION-AND-CONTRACT-FLOW.md").read_text(encoding="utf-8")
    for route in policy["pre_assessment_routes"]:
        expected = f"| {route['priority']} | `{route['id']}` |"
        assert expected in documentation, route["id"]


def test_loan_documentation_matches_factual_schedule_read_behavior():
    documentation = (ROOT / "docs/LOAN-ACCOUNT.md").read_text(encoding="utf-8").casefold()
    assert "`loan_information`" in documentation
    assert "`banking.loans.overview`" in documentation
    assert "earliest scheduled installment" in documentation
    assert "after the current business date" in documentation
    assert "payment tracking as `not_tracked`" in documentation
    assert "factual schedule request should not be replaced" in documentation


def test_financial_analysis_documentation_matches_registered_event_and_period_contracts():
    registry = json.loads((ROOT / "shared/contracts/registry.json").read_text(encoding="utf-8"))
    analysis = registry["intents"]["TRANSACTION_ANALYSIS"]["execution_plan"]
    periods = analysis["semantic_inputs"]["period"]["allowed_values"]
    concepts = set(registry["semantic_concepts"])
    transaction_docs = (ROOT / "docs/TRANSACTION-ANALYSIS-CAPABILITY.md").read_text(
        encoding="utf-8"
    )
    concept_docs = (ROOT / "docs/SEMANTIC-CONCEPTS.md").read_text(encoding="utf-8")
    flow_docs = (ROOT / "docs/INTERPRETATION-AND-CONTRACT-FLOW.md").read_text(encoding="utf-8")
    assert "last_calendar_year" in periods
    assert "last_calendar_year" in transaction_docs
    assert "previous complete calendar year" in transaction_docs
    assert "rolling 365-day window" in transaction_docs
    assert "FINANCIAL_OUTGOING_ACTIVITY" in concepts
    assert "FINANCIAL_OUTGOING_ACTIVITY" in concept_docs
    assert "inflows" in flow_docs and "outflows" in flow_docs
    assert "before any capability" in flow_docs.casefold()
    assert "customer-authored" in transaction_docs.casefold()


def test_policy_monitor_is_a_first_class_operational_capability_in_public_docs():
    index = (ROOT / "docs/README.md").read_text(encoding="utf-8")
    guide = (ROOT / "docs/POLICY-MONITOR.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    architecture = (ROOT / "docs/ARCHITECTURE.md").read_text(encoding="utf-8")
    security = (ROOT / "docs/SECURITY-BOUNDARIES.md").read_text(encoding="utf-8")
    audit = (ROOT / "docs/AUDIT-TRAIL.md").read_text(encoding="utf-8")

    assert "[Policy Monitor and operational observability](POLICY-MONITOR.md)" in index
    assert "INTELLIGENCE → Policy monitor" in guide
    assert "REQUIRES_INPUT" in guide and "SUPPRESSED" in guide
    assert "filters narrow the event rows, not the window-wide summary cards or chart" in guide
    assert "policy_monitor:read" in guide
    assert "hypothetical blocked attempt" in guide
    assert "Policy monitor under INTELLIGENCE" in architecture
    assert "Policy Monitor for selected normalized enforcement decisions" in security
    assert "separately by [Policy Monitor](POLICY-MONITOR.md)" in audit
    assert "[Policy Monitor](docs/POLICY-MONITOR.md)" in readme
    assert not list((ROOT / "docs").glob("RELEASE-NOTES-*.md"))
