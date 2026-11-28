"""Keep the generated semantic coverage inventory aligned with OCCF."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.generate_semantic_contract_coverage import render_semantic_coverage

ROOT = Path(__file__).resolve().parents[1]


def test_semantic_coverage_document_is_generated_from_the_canonical_registry():
    registry = json.loads(
        (ROOT / "shared" / "contracts" / "registry.json").read_text(encoding="utf-8")
    )
    expected = render_semantic_coverage(registry)
    actual = (ROOT / "docs" / "SEMANTIC-CONTRACT-COVERAGE.md").read_text(encoding="utf-8")
    assert actual == expected


def test_semantic_coverage_inventory_includes_every_registered_intent():
    registry = json.loads(
        (ROOT / "shared" / "contracts" / "registry.json").read_text(encoding="utf-8")
    )
    document = render_semantic_coverage(registry)
    for intent_id in registry.get("intents", {}):
        assert f"`{intent_id}`" in document
