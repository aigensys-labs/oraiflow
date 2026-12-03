#!/usr/bin/env python3
"""Generate an intent-by-intent semantic contract inventory from OCCF."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "shared" / "contracts" / "registry.json"
OUTPUT_PATH = ROOT / "docs" / "SEMANTIC-CONTRACT-COVERAGE.md"


def _names(values: Any) -> str:
    if not isinstance(values, list) or not values:
        return "—"
    return ", ".join(f"`{str(value)}`" for value in values)


def _escape_cell(value: Any) -> str:
    return " ".join(str(value or "—").replace("|", "\\|").split())


def render_semantic_coverage(registry: dict[str, Any]) -> str:
    """Render a deterministic coverage report from the canonical OCCF registry."""
    intents = registry.get("intents") or {}
    rows: list[str] = []
    with_semantics = 0
    for intent_id, intent in intents.items():
        plan = intent.get("execution_plan") if isinstance(intent, dict) else {}
        plan = plan if isinstance(plan, dict) else {}
        semantics = plan.get("semantic_inputs") or {}
        semantics = semantics if isinstance(semantics, dict) else {}
        if semantics:
            with_semantics += 1
        semantic_fields = _names(sorted(semantics))
        required = _names(plan.get("required_slots", []))
        required_entities = _names(plan.get("required_entities", []))
        optional = _names(plan.get("optional_slots", []))
        optional_entities = _names(plan.get("optional_entities", []))
        capability = plan.get("capability") or plan.get("capability_id")
        supporting = plan.get("supporting_capabilities", [])
        if capability:
            capability_text = f"`{capability}`"
        else:
            capability_text = "—"
        if supporting:
            capability_text += "<br>Supporting: " + _names(supporting)
        presentation = plan.get("presentation") or "—"
        response_mode = plan.get("response_mode") or "—"
        recognition = intent.get("recognition") if isinstance(intent, dict) else {}
        recognition_mode = recognition.get("mode", "—") if isinstance(recognition, dict) else "—"
        row_template = (
            "| `{intent}` | {recognition} | {mode} | {semantic} | {required} | "
            "{required_entities} | {optional} | {optional_entities} | "
            "{capability} | `{presentation}` |"
        )
        rows.append(
            row_template.format(
                intent=_escape_cell(intent_id),
                recognition=_escape_cell(recognition_mode),
                mode=_escape_cell(response_mode),
                semantic=semantic_fields,
                required=required,
                required_entities=required_entities,
                optional=optional,
                optional_entities=optional_entities,
                capability=capability_text,
                presentation=_escape_cell(presentation),
            )
        )

    concepts = registry.get("semantic_concepts") or {}
    concept_rows: list[str] = []
    for concept_id, concept in concepts.items():
        if not isinstance(concept, dict):
            continue
        for intent_id, route in (concept.get("routes") or {}).items():
            if not isinstance(route, dict):
                continue
            slot_values = route.get("slots") or {}
            fields = ", ".join(f"`{key}={value}`" for key, value in slot_values.items()) or "—"
            concept_rows.append(
                f"| `{_escape_cell(concept_id)}` | "
                f"{_escape_cell(concept.get('description'))} | "
                f"`{_escape_cell(intent_id)}` | {fields} |"
            )

    total = len(intents)
    percentage = (100 * with_semantics / total) if total else 0
    lines = [
        "# Semantic Contract Coverage",
        "",
        (
            "This inventory is generated from `shared/contracts/registry.json`. The registry "
            "remains the source of truth; this document is a review aid, not a second "
            "contract definition."
        ),
        "",
        (
            f"Current coverage: **{with_semantics} of {total} intents "
            f"({percentage:.1f}%)** declare rich `semantic_inputs`."
        ),
        "",
        (
            "A missing `semantic_inputs` entry does not automatically mean an intent is "
            "unsupported. Some simpler intents are governed by deterministic recognition, "
            "required/optional slots or entities, presentation preflight, or a registered "
            "resource. It does mean that their customer-meaning fields do not yet have the "
            "richer field-level evidence, allowed-value and default policy defined by "
            "`semantic_inputs`."
        ),
        "",
        (
            "| Intent | Recognition | Response mode | Rich semantic fields | Required slots | "
            "Required entities | Optional slots | Optional entities | "
            "Primary/supporting capabilities | Presentation |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|",
        *rows,
        "",
        "## Shared semantic concepts",
        "",
        (
            "The registry also declares reusable `semantic_concepts`. A concept is a "
            "compositional language contract: every `all_of` phrase group must match at "
            "least one registered alternative, and every group represents an independent "
            "evidence dimension. Phrase duplicates or whole-phrase containment across "
            "groups are rejected, so one lexical span cannot satisfy two conditions. Any "
            "`none_of` phrase vetoes the match. Each matched concept can route to one or "
            "more registered intents and provide candidate semantic slot values."
        ),
        "",
        (
            "The runtime uses this shared definition for discovery and slot-evidence repair. "
            "Concept matches are interpretation evidence, not execution authority. Registry "
            "validation enforces both directions of the concept-to-intent reference, validates "
            "routed slot values against the target intent's allowed values, and rejects "
            "stale or one-sided routes."
        ),
        "",
        (
            "The deterministic transaction fast path also checks for incompatible concept "
            "slot values. If one customer message selects both incoming and outgoing activity, "
            "it does not silently select one direction or fill the conflict with a default; "
            "the message proceeds to contextual interpretation."
        ),
        "",
        "| Concept | Meaning | Routed intent | Candidate semantic fields |",
        "|---|---|---|---|",
        *concept_rows,
        "",
        "## Recommended enrichment order",
        "",
        (
            "1. **Transfer preparation:** formalize amount, currency, beneficiary, source-account "
            "identity and source-account preference semantics. Preserve the current transfer "
            "workflow as the execution authority; semantic definitions must not grant payment "
            "authority."
        ),
        (
            "2. **Workspace navigation and account selection:** define canonical workspace/account "
            "selectors, disambiguation behavior and safe defaults. Continue to derive executable "
            "action arguments from the UI contract and registry."
        ),
        (
            "3. **Saved-contact lookup:** formalize the contact-name selector and ambiguity "
            "policy while keeping contact matching inside the authenticated MCP boundary."
        ),
        (
            "4. **Loan and financial-health explanations:** define only question scope/selector "
            "fields that materially improve evidence retrieval; avoid empty or decorative "
            "semantic fields."
        ),
        (
            "5. **Simple account/transaction reads:** add semantic fields only when user language "
            "actually changes query scope or interpretation; retain deterministic presentations "
            "where they remain clearer and safer."
        ),
        "",
        "## Contract design rules",
        "",
        (
            "- Semantic fields describe meaning, evidence and disambiguation—not tool or service "
            "routing."
        ),
        "- The Agent Runtime compiles validated semantic values into OCCF capability arguments.",
        (
            "- Every field with controlled values declares allowed values; defaults must have "
            "an explicit policy."
        ),
        (
            "- Requiredness, optionality and entity scope must have one authoritative declaration. "
            "Do not duplicate a field in legacy slot/entity metadata and `semantic_inputs`."
        ),
        (
            "- A semantic contract change requires registry validation, planner tests, "
            "representative language tests and an end-to-end UI outcome test."
        ),
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    """Regenerate the semantic contract coverage documentation."""
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    OUTPUT_PATH.write_text(render_semantic_coverage(registry), encoding="utf-8")
    print(f"Generated {OUTPUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
