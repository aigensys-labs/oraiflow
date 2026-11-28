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
    profiles = {item["profile_id"] for item in policy["conversation_resolution"]["profiles"]}
    assert profiles
    for profile_id in profiles:
        assert f"`{profile_id}`" in docs
    assert "NEEDS_INTERPRETATION" in docs
    assert "existing structured" in docs.casefold()
