# Contextual conversation resolution

## Purpose

ORAIflow uses one policy-driven resolution mechanism to decide whether a new customer message continues an active interaction or should be interpreted as a new request. The mechanism combines high-confidence deterministic strategies with the existing structured LLM interpretation call. It does not add a separate model call, service, capability registry or execution authority.

The governing rule is:

> Resolve deterministically when one registered interpretation is unambiguous. Otherwise abstain and let the existing interpreter reason over the current message and relevant conversation context.

An abstention is a normal result, not an error. A deterministic strategy must never force an uncertain message into an old context.

## Responsibility boundaries

| Concern | Owner | Responsibility |
|---|---|---|
| Context candidate discovery | Domain adapters and `PendingTaskContext` | Identify currently active tasks, offers, selections and topics from validated state/transcript evidence |
| Shared resolution lifecycle | `shared/conversation_resolution.py` | Apply configured deterministic strategies or return `NEEDS_INTERPRETATION`; validate model decisions against active context and profile policy |
| Per-context policy | `shared/contracts/decision_routing.json` | Declare eligible context types, deterministic strategies, allowed outcomes and model-visible context fields |
| Contextual language understanding | Existing `TurnInterpretationAssessment` call in `task_interpretation.py` | Decide whether the message accepts, declines, continues, modifies, answers, selects a bounded candidate, changes topic or starts a new request |
| Task and capability planning | `task_planner.py` + OCCF | Validate intent/evidence, derive the execution plan and required inputs |
| Domain state transition | Existing task/workflow owner | Consume, continue, close or supersede the referenced interaction |
| Consequential authorization | Banking Kernel / frontend-action lifecycle | Enforce authority independently of conversation meaning |

The LLM may describe the relationship between the message and context. It cannot authorize a capability, choose a tool, create a frontend action or bypass OCCF validation.

## Context types are distinct

The shared resolver works with typed candidates and returns one of three explicit outcomes:

| Result | Meaning | Next step |
|---|---|---|
| `NO_CONTEXT` | No eligible contextual interaction was found | Continue ordinary request interpretation/routing |
| `DETERMINISTIC` | One configured strategy resolved one eligible context with an allowed high-confidence action | Validate and hand off to the existing context/domain owner |
| `NEEDS_INTERPRETATION` | Context is present but no safe deterministic decision was available, or multiple contexts/profiles compete | Supply the profile-approved context to the existing structured LLM assessment |

It does not collapse every kind of pending state into one generic task:

- **Pending task** — an unfinished request, such as transaction analysis awaiting a period or a transfer awaiting a verified recipient choice.
- **Assistant offer** — an optional continuation proposed by the assistant, such as a worked example or a deeper explanation.
- **Selection** — a bounded choice, such as a pending navigation confirmation or contact candidate set.
- **Active topic** — the current educational/conversational subject, which may inform a follow-up without implying an unfinished operation.

These contexts share stable identity, owner message, active state and serialization conventions. Their domain payloads and lifecycle semantics remain separate. Declining an educational offer does not cancel an unrelated banking task; a new request can supersede an old offer without deleting historical transcript evidence.

## Resolution lifecycle

1. **Restore and discover context.** Domain adapters extract only relevant, active candidates from typed state and the recent transcript. An old offer is not active merely because it appears somewhere in conversation history.
2. **Apply the configured deterministic strategy.** The engine runs only strategies declared for the profile. A deterministic decision is accepted only when one eligible candidate/profile is unambiguous, the strategy returns an allowed action, and its confidence meets the policy threshold. For example, a standalone, registered confirmation such as `yes`, `no`, `ok` or `alright` after one eligible offer can be resolved without a model call.
3. **Abstain when context is ambiguous.** Compound replies, modified requests, unrelated questions, competing contexts and unrecognized language return `NEEDS_INTERPRETATION`. This is the expected path into the existing structured interpretation call; it is not an error or a second model call.
4. **Interpret in context.** `TurnInterpretationAssessment` may return a `conversation_resolution` decision referencing the exact active `context_id`. Supported actions include `ACCEPT_CONTEXT`, `DECLINE_CONTEXT`, `CONTINUE_CONTEXT`, `MODIFY_CONTEXT`, `ANSWER_CLARIFICATION`, `SELECT_CANDIDATE`, `NEW_REQUEST`, `CHANGE_TOPIC` and `ASK_CLARIFICATION`.
5. **Validate the decision.** The runtime checks that the referenced context is still active, belongs to the supplied turn/conversation context and permits the selected action under its profile. Stale references and disallowed actions are rejected. A context-free `NEW_REQUEST` or `CHANGE_TOPIC` proceeds to normal task interpretation/planning.
6. **Use the existing domain owner.** The runtime hands a validated continuation to Academy/Knowledge, the pending-task planner, navigation or the relevant workflow. OCCF and the existing execution owners remain authoritative.
7. **Update the lifecycle.** A consumed offer is completed, a declined offer is cancelled, a pending task is continued or superseded, and a topic may remain active for subsequent natural questions. Replayed messages cannot consume the same interaction twice.

## Deterministic strategies and LLM fallback

The deterministic strategy is intentionally narrow. It is an optimization for clearly registered outcomes, not an exhaustive language parser. For instance, a standalone affirmative after one active offer can be accepted immediately. `Sure, but show me a numerical example` is compound and should be interpreted contextually. `Show me my accounts` should be understood as a new request even if an old educational offer exists.

The interpreter path is first-class. It uses the structured assessment call already made for the turn; the engine does not create a dialogue-classification call of its own. If the interpretation is uncertain, the agent should ask a focused question rather than silently dropping the context or emitting a generic capability fallback.

## Declarative profiles

`shared/contracts/decision_routing.json` contains the validated `conversation_resolution` section. Each profile declares:

- `profile_id` and allowed `context_types`;
- deterministic strategy identifiers and deterministic actions;
- LLM-interpretable actions;
- `model_context_fields`, an allow-listed projection of semantic context that may be supplied to the interpreter.

The current policy is `oraiflow.default`, revision `5`, with a deterministic confidence threshold of `0.99`. Its built-in deterministic strategies are `binary_confirmation` and `exact_registered_selection`; domain adapters can supply a bounded strategy under the same typed contract. The profile does not contain Python code or capability mappings. Strategy implementations are reviewed, typed functions registered in `shared/conversation_resolution.py` or a domain adapter supplied under the same strategy contract. `decision_routing.py` validates profile IDs, unique entries, action compatibility and model-context field allowlists. The JSON Schema is generated from the Pydantic policy model.

Only semantic context is projected to the model. Runtime-only workflow/action IDs, tool names, capability IDs, executable arguments, customer identifiers and authorization data remain server-side. The model receives the stable `context_id` it must reference, the profile/type, allowed semantic outcomes and only the profile-approved payload fields.

## Current profile coverage

| Profile | Context | Deterministic strategy | Uncertain path |
|---|---|---|---|
| `assistant_offer` | Assistant offer | High-confidence binary confirmation | Existing interpreter decides acceptance, decline, modification, topic change or new request |
| `pending_task` | Unfinished semantic task | None; task-slot evidence remains owned by OCCF/task interpretation | Existing interpreter continues, modifies, answers or supersedes the pending task |
| `navigation_destination` | Pending workspace destination | Exact registered label/alias; binary cancellation | Existing interpreter selects a registered candidate from an indirect description, changes topic or asks a targeted clarification |
| `navigation_confirmation` | Pending workspace confirmation | High-confidence binary confirmation | Existing interpreter handles modified, unrelated or ambiguous replies |
| `contact_selection` | Bounded candidate selection | Exact registered name/ordinal/bank-suffix match | Existing transfer workflow keeps ambiguous candidate selection bounded and lets unrelated requests return to normal interpretation |
| `active_topic` | Ongoing educational topic | None | Existing interpreter decides whether to continue, modify or change topic |
| `recent_result` | Most recent completed transaction-analysis read | Exact registry-backed slot/entity deltas are merged into a fresh read assessment; complete standalone reads retain their normal fast path | Ambiguous or unregistered follow-ups use the existing structured interpreter; the task planner schedules a fresh read |

`recent_result` is deliberately not a pending task. The context adapter requires a successful (including a zero-match result) or partial transaction-analysis result that passes OCCF output-envelope validation. A successful result with `transaction_count=0` is projected as the semantic outcome `EMPTY`; the underlying OCCF envelope remains a validated `SUCCESS`. It projects only the previous customer question, explicitly evidenced registered semantic slots/entities and result outcome. Registered exact deltas such as a new merchant/category or period can be merged deterministically; a complete standalone question is handled by the ordinary registered read fast path, while ambiguous or unregistered fragments use the existing structured interpreter. It does not retain prior tool calls, executable arguments, capability permissions or result payloads. The context is supplied only when no live interaction owns the next reply. A follow-up always creates a new task and fresh backend read; the completed task remains closed.

The conversation excerpt is bounded by customer-visible human/assistant messages rather than raw protocol message count. Tool messages and assistant tool-call envelopes do not consume the conversational history budget, so a tool-heavy turn cannot evict the customer question needed to understand the next follow-up.

Domain adapters may still perform necessary bounded parsing (for example ordinal contact selection or extracting a registered transfer amount). They use the shared resolution contract and do not create an alternate conversation interpreter.

## Observability

Relevant structured log events include:

- `conversation_context_resolved` — records profile, action, context ID and whether resolution was deterministic or LLM-validated;
- `conversation_resolution_rejected` — records why a proposed model reference/action did not satisfy the active profile contract;
- `agent_interpretation_prompt_profile` — records the number of pending interactions supplied to the existing interpretation call.

Logs should not include full customer text, raw contact records, executable arguments, authorization tokens or sensitive payloads.

## Testing requirements

The deterministic suite must cover high-confidence acceptance/rejection, abstention on compound or unrelated messages, competing contexts, stale/consumed context IDs, profile action restrictions, model-context projection, pending-task preservation and deterministic domain strategies. Integration/acceptance tests must cover the actual UI–CopilotKit–AG-UI–Agent path, repeated snapshots, browser receipts and multi-turn continuation using a configured provider.

A unit test passing does not prove a hosted model will generalize to all natural language. The browser/provider acceptance suite is a separate release gate.

## Source map

- Shared engine and contracts: `shared/conversation_resolution.py`
- Profile policy and generated JSON Schema: `shared/contracts/decision_routing.json`, `shared/contracts/decision_routing.py`, `shared/contracts/decision_routing.schema.json`
- Structured LLM decision: `services/agent_runtime/task_interpretation.py`
- Agent context projection and LLM decision handling: `services/agent_runtime/agent.py`
- Pending state envelope: `shared/pending_task.py`
- Existing domain adapters: `services/agent_runtime/academy.py`, `services/agent_runtime/navigation.py`, `shared/contact_resolution.py`, `shared/transfer_workflow.py`
- Tests: `tests/test_conversation_resolution.py` and the existing Academy/navigation/contact/task/transfer test modules.
