# Shared Semantic Concepts

**OCCF registry:** `1.5.33`

ORAIflow uses registry-owned compositional semantic concepts to keep intent discovery, semantic slot evidence and planning aligned. This avoids separate, drifting lists of discovery phrases, slot markers and cross-intent exclusions. The canonical definitions live in `shared/contracts/registry.json` under `semantic_concepts`.

## Concept structure

Each concept declares:

- a stable uppercase concept ID and human-readable meaning;
- one or more `match.all_of` phrase groups, where each group contains alternatives and at least one alternative from every group must match; groups represent independent evidence dimensions and may not share or contain one another’s phrases;
- optional `match.none_of` veto phrases;
- one or more registered intent routes with a strong evidence score and candidate semantic slot values.

Matching normalizes punctuation and whitespace and uses bounded phrase containment. Registry validation rejects duplicate normalized phrases, phrase overlap between `all_of` groups, self-veto exclusions and routes that are simultaneously included and excluded by the same intent. These checks ensure that one word cannot satisfy multiple independent conditions. This is a conservative evidence matcher, not a general language model or a regular-expression rules engine. It does not interpret arbitrary sentence structure. The existing structured interpreter remains responsible for uncertain, compound, indirect and unsupported language.

## Current financial concepts

| Concept | Meaning | Route | Candidate slot values |
|---|---|---|---|
| `FINANCIAL_INCOMING_ACTIVITY` | Read-only query about money received or earned | `TRANSACTION_ANALYSIS` | `flow=inflows` |
| `FINANCIAL_RECURRING_INCOME` | Screening for recorded recurring salary/payroll-like inflows | `TRANSACTION_ANALYSIS` | `flow=inflows`, `analysis_mode=recurring_inflows` |
| `FINANCIAL_HISTORICAL_TRANSFER` | Query about outgoing transfers already recorded in transaction history | `TRANSACTION_ANALYSIS` | `flow=outflows`, `transfer_scope=category_transfers_only` |
| `FINANCIAL_OUTGOING_ACTIVITY` | Query about spending or other outgoing activity already recorded in transaction history | `TRANSACTION_ANALYSIS` | `flow=outflows` |
| `FINANCIAL_NET_CASH_FLOW` | Personal calculation of signed booked inflows plus outflows, with categorized `TRANSFER` rows excluded by default | `TRANSACTION_ANALYSIS` | `flow=all`, `analysis_mode=net_cash_flow` |

The net-cash-flow concept is scoped to personal historical calculations; general cash-flow definitions, budgeting guidance and forecasts remain Academy education. MCP enforces that `analysis_mode=net_cash_flow` cannot be combined with a one-sided flow override, and the renderer discloses whether categorized transfers were included. The historical-transfer concept is explicitly distinct from an imperative request to prepare a new transfer. Incoming `get paid` wording is not treated as an outgoing transfer. The internal stored category identifier `TRANSFER` is accepted at trusted API/MCP boundaries but is not a customer-facing category alias; the semantic concept supplies that selector so the ordinary verb `transfer` cannot be misclassified as a category. Ordinary income and spending analyses exclude recorded `TRANSFER` category rows by default. This is a conservative category boundary, not a guarantee that every own-account movement is classified correctly in the source ledger.

## How runtime consumers use concepts

1. `shared/contracts/registry.py::match_semantic_concepts` matches the registry definitions.
2. `services/agent_runtime/intent_contracts.py::discover_intent_candidates` surfaces a concept only through the target intent's `semantic_discovery.concepts` reference and matching route. It carries the concept meaning, exact matched phrases and candidate field-value hints to the interpreter.
3. `task_interpretation.py` uses the same concept mapping to repair and validate semantic evidence. Candidate details are advisory interpretation evidence only; they are not final slots, tool arguments or execution authority.
4. `task_planner.py` compiles validated semantic values through the target intent's registered plan. The Banking capability boundary remains responsible for schema, identity, authorization and data access.

The registry validator enforces both directions of concept/intent references. Every concept route must be referenced by its target intent, every intent reference must point back to a route, and every routed slot value must be allowed by the destination intent's semantic-input contract.

## Ambiguity and fast-path behavior

The deterministic transaction-analysis fast path requires a single high-confidence registered read and unambiguous semantic fields. If matched concepts select different values for the same field—for example both `inflows` and `outflows`—the fast path abstains. The planner repeats this conflict check after model interpretation, before a capability can be scheduled. The current single-task transaction contract asks a focused clarification rather than silently choosing one side or returning a partial aggregate. This is intentionally conservative; independent multi-event result composition is not claimed until the runtime represents and validates separate subplans.

A complete request remains eligible for its deterministic path even when a bounded `recent_result` context exists. Only genuine fragments (for example, “and coffee?” or “and grocery?”) inherit the previous analytical scope through the shared conversation resolver and create a fresh read. The semantic frame retains each validated slot/entity together with its original customer-authored evidence quote across multiple hops; a delta replaces only the field it explicitly changes. Unproven values are dropped rather than inherited from defaults or tool arguments. Completed task state and execution authority are never reopened.

## Extending the contract

When adding a reusable financial concept:

1. Add it to the canonical `semantic_concepts` section in the OCCF registry.
2. Add its ID to each target intent's `semantic_discovery.concepts` and declare a route back from the concept. Registry validation rejects one-sided references.
3. Map only fields declared by the target intent and choose values from their `allowed_values`.
4. Keep each `all_of` group semantically independent. Do not repeat a normalized phrase across groups or include a phrase in one group that is wholly contained by a phrase in another; one lexical span must not satisfy two conditions. Keep future, educational and imperative boundaries in `none_of` where they are semantically out of scope.
5. Add conformance tests for representative paraphrases, complete planned arguments, positive/negative boundaries and any conflicting concept values. Include adjacent imperative action wording to prove it is not misrouted.
6. Regenerate frontend contracts and semantic coverage, then run the full backend CI and configured-provider/browser acceptance.

Focused conformance tests live in `tests/test_semantic_concept_conformance.py`; compositional financial-analysis tests live in `tests/test_compositional_financial_analysis.py`; broader transaction planner coverage lives in `tests/test_semantic_planner_regressions.py` and `tests/test_task_interpretation.py`. Do not add a separate synonym dictionary, phrase-specific runtime branch, second interpretation call or new resolver/service for a concept change.
