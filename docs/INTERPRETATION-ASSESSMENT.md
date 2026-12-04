# Interpretation Assessment — current protocol

**OCCF registry:** `1.5.33`

## Purpose and authority boundary

The LLM interprets the customer's language, current turn, permitted conversation references and minimized application context. It proposes registered semantic tasks. It does not choose executable tools, create capability arguments, select SQL, authorize actions or establish financial truth.

The Agent Runtime validates the proposed assessment, resolves it against the canonical OCCF registry, derives task classes, compiles capability inputs and validates the result before the owning boundary executes it.

## Model-facing assessment

The current `TurnInterpretationAssessment` is a strict, versioned schema. It carries:

- Top-level resolution and, when necessary, a customer-facing clarification message.
- Up to five proposed tasks, each with a registered `intent_id` and requested outcome.
- Task resolution, scalar slots and entities, field-specific evidence and applicable confidence dimensions.
- Allowed conversation-message references for supported contextual follow-ups.

Evidence items identify a field, source (`current_turn`, `conversation`, `assistant_context`, `application_context` or `capability_result`) and an exact source quote. Extra fields are rejected. Values are normalized only within the schema's documented scalar rules; arbitrary nested arguments are not accepted.

The provider-native Pydantic/JSON-schema structured-output path is preferred where supported. `oraiflow_assess_turn` remains a bounded compatibility transport for providers that need it. It is an assessment transport, not an executable capability. Private child model calls are isolated from customer-facing AG-UI publication.

## What the model can know about contracts

The prompt receives the full registered intent catalogue plus a compact OCCF-derived decision map. For intents that declare `semantic_inputs`, the model receives field location, meaning, allowed canonical values, defaults and their policy, and concise outcome semantics.

The following remain runtime-owned and are not exposed as executable instructions to the model:

- Capability IDs and MCP tool names as a selection authority.
- Semantic-to-capability argument mappings.
- Raw MCP/backend JSON Schemas and SQL.
- Customer/tenant identity and authorization context.
- Frontend action IDs and Kernel operations.

Lexical intent discovery (exact phrases, shared compositional semantic concepts, keywords, typo-tolerant matching and canonical deterministic routes) is a candidate/optimization mechanism. Shared concepts are defined once in OCCF and contribute advisory candidate slot evidence to both discovery and semantic evidence repair. Keyword-only hits remain weak hints and cannot qualify for deterministic financial reads. The full registered intent catalogue is still provided to the model in the model-backed path. Candidate matches do not prove intent and must not be treated as a supported-language whitelist.

## Contextual conversation decision

The assessment envelope includes an optional `conversation_resolution` object. It describes the semantic relationship between the current customer message and one of the active, profile-approved interaction contexts supplied to the interpreter. It can accept, decline, continue, modify or answer a context, select a candidate from a bounded active selection, ask a contextual clarification, or identify a new request/topic. Context-consuming decisions must reference the exact supplied `context_id`; candidate selection must name a candidate in that context. Runtime validation checks that the reference remains active and that the profile permits the action.

This field is not an execution instruction. The model cannot select capabilities, tools, arguments, frontend actions or financial authority through it. Uncertain deterministic resolution is handled by the existing structured assessment call, not by an additional dialogue-classification call. See [Contextual Conversation Resolution](CONVERSATION-RESOLUTION.md).

## Runtime validation and planning

The runtime validates registry membership, task shape, field declarations, evidence-source rules, confidence policy and supported semantic values. For a field already declared by OCCF, the planner also canonicalizes its location when the model places it in `slots` instead of `entities` (or the reverse); conflicting duplicate values are still rejected. The planner resolves contract-declared defaults only when the customer has not supplied a conflicting value, derives required fields from OCCF schemas and workflow rules, and compiles only through registered mappings. It then validates the final argument object against the capability schema.

For transaction analysis, concept recognition is shared across incoming activity, recurring-income screening, historical transfers and ordinary outgoing activity. `last year` maps to the previous complete calendar year (`last_calendar_year`); `past year`, `last 365 days` and `last 12 months` remain a rolling 365-day window. `FINANCIAL_NET_CASH_FLOW` is a personal historical read concept with `flow=all` and `analysis_mode=net_cash_flow`; general cash-flow explanations remain Academy education. If two concepts set incompatible values for a semantic field, the fast path abstains and the planner applies the same check after model interpretation, asking a focused clarification before execution. The planner must never execute a partial result selected from one side of a compound financial request. A `recent_result` context retains a validated multi-turn semantic frame only when every inherited field has source evidence traceable to prior customer-authored text; defaults, tool arguments and result payloads are not inherited as evidence.

For transaction analysis, one high-confidence registered semantic phrase or shared semantic concept can use the deterministic read path when its semantic slots and category/merchant selector are unambiguous under the same OCCF contract. Canonical category aliases such as `transport`, `transportation` and `transit` resolve to the same category and therefore the same route; an exact registered merchant such as `coffee` can use that path too. An exact recipient phrase after an explicit historical-send request is only a literal description filter and never a contact identity assertion. Novel merchant/payer values, likely spelling corrections and ambiguous selectors remain on the contextual interpretation path. A completed transaction result does not disable a fully specified read fast path: exact standalone requests are handled independently, while recognized elliptical deltas can merge only explicitly evidenced prior scope into a fresh read task. All paths still delegate to canonical OCCF validation and planning.

An LLM-proposed clarification is provisional. A read task may proceed when the registered contract supplies a safe default and all validation passes. Missing beneficiary, amount, currency, source-account or other consequential workflow requirements remain subject to their explicit workflow guards. Confidence is an interpretation-quality signal, never a financial authorization signal.

The `orai_*` adapter in `services/agent_runtime/interpretation.py` is retained as an internal compatibility bridge into the existing final OCCF validation/ToolNode path. It is not part of the model-visible contract and should only be removed after the downstream validation boundary is migrated and conformance-tested.

## Current semantic coverage and limitations

The registry contains 17 intents. Three currently declare the richer `semantic_inputs` model:

- `ACCOUNT_TOTAL_BALANCE` — explicit all-account scope and aggregation semantics.
- `TRANSACTION_EXPLANATION` — supported `latest` selector and default.
- `TRANSACTION_ANALYSIS` — bounded period, flow, measure, grouping and analysis-mode semantics.

Other intents still rely more heavily on required/optional slots, entities, descriptions, workflow rules and resource metadata. This is a meaningful incompleteness, not evidence that all intents share one fully developed semantic contract.

The deterministic candidate ranker remains useful for canonical fast paths and relevance hints, but unseen-language generalization has not been demonstrated with a held-out, configured-provider benchmark. For registered semantic fields that declare OCCF evidence phrases, the runtime recovers omitted or unevidenced fallback values from an unambiguous current-turn phrase before evidence validation. A field-level model proposal with contradictory evidence is not silently rewritten; it remains subject to the normal validation gate. Unmentioned optional semantic fields are removed from the model proposal so the planner can apply their registered defaults after evidence validation. Explicit but unsupported selectors remain unresolved and must not silently become defaults. This is bounded contract-based evidence repair, not a universal natural-language entailment solution; provider-backed evaluation remains required.

## Provider and verification caveat

`LLM_PROVIDER=demo` is the default in the sample Compose configuration. It uses a deterministic demo graph and is not semantically equivalent to the hosted/local model-backed interpreter. Semantic acceptance must record and verify the actual provider/model and exercise the customer path: React/CopilotKit → AG-UI → LangGraph → planner → MCP/browser → response receipt.

Automated unit and contract tests are useful for deterministic behavior, but they do not prove semantic quality with a configured model provider. A deployment should validate the complete customer path through React/CopilotKit, AG-UI, the Agent Runtime, planner, MCP and database using the provider and model that will actually be enabled. Unit results must not be presented as end-to-end acceptance.

## Source map

- Model schema, prompt, parsing: `services/agent_runtime/task_interpretation.py`
- Evidence/confidence validation and compatibility adapter: `services/agent_runtime/interpretation.py`
- Canonical semantic/capability definitions: `shared/contracts/registry.json`
- Registry validation: `shared/contracts/registry.py`
- Semantic-to-capability compilation: `services/agent_runtime/task_planner.py`
- Deterministic route/decision map: `shared/contracts/decision_routing.json`, `services/agent_runtime/decision_router.py`
- Behavioral lifecycle: [Interpretation and Contract Flow](INTERPRETATION-AND-CONTRACT-FLOW.md)
- Test execution and behavioural evaluation guidance: [Test Guide](../tests/README.md)
