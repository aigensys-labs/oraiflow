# Architecture and module guide

## Design principle

ORAIflow is a **modular Banking Kernel with an agent-facing experience and outbox-backed workflow orchestration**. The architecture keeps probabilistic interpretation separate from financial authority and avoids creating a separate microservice for every business capability.

> **The LLM interprets. MCP exposes capabilities. The Banking Kernel authorizes. Temporal coordinates workflows. The synthetic ledger determines demo financial truth.**

## Runtime architecture

```mermaid
flowchart TB
  C[Customer] --> UI[React customer workspace]
  UI --> N[Nginx reverse proxy]
  N --> CR[CopilotKit Runtime · TypeScript]
  CR -->|AG-UI + service token| AG[Agent Runtime · LangGraph]
  AG <--> MODEL[Demo / Ollama / OpenAI-compatible / Anthropic]
  AG <-->|MCP Streamable HTTP| MCP[MCP capability server]
  MCP -->|SELECT-only role| DB[(PostgreSQL)]

  N --> API[Banking Core API / Kernel]
  API -->|profile, dashboard, reads| DB
  API -->|preview + confirmed command| POLICY[Identity + policy + command handling]
  POLICY -->|Atomic approval + command + audit + outbox| DB
  DB --> DISP[Worker / outbox dispatcher]
  DISP --> TEMP[Temporal Service]
  TEMP --> WORK[Temporal Worker]
  WORK --> PORT[LedgerPort]
  PORT --> LEDGER[SyntheticPostgresLedgerAdapter]
  LEDGER --> DB
  DB --> UI

  UI -. diagnostic only .-> N
  N -. POST /api/chat .-> API
  API -. internal direct chat proxy .-> AG
```

The solid upper route is the normal customer assistant path. The dotted `/api/chat` route is deliberately retained for read/agent/MCP developer diagnostics and does not synthesize transfer drafts; transfer preparation uses the primary CopilotKit/AG-UI path and Contacts contract. The React UI does not use it for normal chat. Nginx proxies `/api/copilotkit/` to Copilot Runtime and `/api/` to the Banking Core API.

## Components and their added value

| Component | Technology / location | Why it exists | What it contributes |
|---|---|---|---|
| Customer workspace | React + Vite + Nginx (`apps/web`) | Give the customer a real application, not only a chat transcript | Overview, Accounts, Payments, Loans, Cards, Contacts, Activity, Profile, Academy, browse-only Knowledge, AI assistant, Controls & audit, Policy monitor under INTELLIGENCE, transfer review and controlled ORAI chat surface |
| CopilotKit React integration | `@copilotkit/react-core` in the browser | Let the app and agent collaborate via a managed lifecycle | Streams turns, shares read-only UI context, registers frontend tools and renders controlled Generative UI components |
| Nginx | `apps/web/nginx.conf` | Keep the browser on one origin and proxy to internal services | Routes `/api/copilotkit/` to Copilot Runtime and `/api/` to Banking Core API; serves the static SPA |
| CopilotKit Runtime | TypeScript (`services/copilot_runtime`) | Provide the browser-facing runtime endpoint | Coordinates CopilotKit requests and forwards agent runs to the Python AG-UI endpoint; scopes local threads to the fixed demo user |
| AG-UI adapter | Python (`services/agent_runtime/agui.py`, `streaming.py`) | Expose the LangGraph graph through the agent-UI streaming protocol | Translates graph events into AG-UI events, reconciles snapshots and suppresses transcript replay. It delegates frontend-action recovery decisions to the shared lifecycle policy rather than owning authorization rules |
| Frontend action lifecycle | `services/agent_runtime/frontend_action_lifecycle.py` | Own one policy for recovering frontend actions from snapshots | Validates registered effect, idempotency, schema and action identity; transfer drafts additionally require an exact pending server-side reservation for the current turn |
| Capability execution | `services/agent_runtime/capability_execution.py` | Own the final execution boundary for registered MCP reads | Validates OCCF input, strips interpretation-only metadata, applies declared timeout/retry behavior, validates result envelopes and redacts model-facing output |
| Context resolution | `shared/conversation_resolution.py` + `shared/contracts/decision_routing.json` | Reuse one deterministic-first / existing-LLM-fallback lifecycle across conversation contexts | Applies policy-configured strategies, safely abstains when uncertain, validates exact active context references and projects only approved semantic context to the interpreter; grants no execution authority |
| Agent Runtime | FastAPI (`services/agent_runtime`) | Isolate model/conversation work from the financial command API | Holds provider credentials, initializes the primary AG-UI graph once per process and composes interpretation, planning, workflow and execution modules |
| LangGraph graph | `services/agent_runtime/agent.py` and `agui.py` | Compose model/tool control flow | Routes validated tasks through the registered execution path; enforces MCP-before-GenUI for financial display components; binds current-turn evidence; returns browser actions without financial write authority |
| Diagnostic demo chat | `services/agent_runtime/demo_chat.py` | Keep the direct no-model diagnostic path out of the graph composition module | Provides limited deterministic read-only examples for `/api/chat`; it cannot create browser actions or prepare transfer drafts |
| Model adapters | LangChain provider integrations | Keep the Banking Kernel independent from a specific model vendor | Supports deterministic demo mode, native Ollama, OpenAI-compatible endpoints and Anthropic |
| MCP client | Python MCP SDK (`services/agent_runtime/mcp_client.py`) | Force agent-to-banking reads through a capability protocol | Provides typed MCP calls and no direct Agent Runtime connection to the Banking Core database |
| MCP server | FastMCP / Streamable HTTP (`services/mcp`) | Create a narrow banking data capability surface | Exposes account, transaction, saved-contact and illustrative loan reads using a separate SELECT-only database login |
| Banking Core API | FastAPI (`services/api`) | Keep application and financial authority on a trusted server boundary | Serves profile/workspace data, creates previews, verifies customer confirmation, applies deterministic policy and exposes command/audit status plus tenant-scoped policy telemetry |
| Banking Kernel modules | `shared/identity.py`, `audit.py`, `previews.py`, `money.py`, `banking/` | Keep core financial logic together without premature microservices | Server-derived identity/capabilities, money validation, signed previews, audit evidence and ledger port |
| PostgreSQL | `postgres` Compose service | Persist the local demo state and handoff records | Holds synthetic accounts/transactions, customer contacts, separate illustrative loan liabilities/schedules, profiles, previews, approvals, commands, audit/outbox/reconciliation data and a separate LangGraph checkpoint schema |
| Transactional outbox | PostgreSQL + worker dispatcher | Avoid losing a command if Temporal is temporarily unavailable | Atomically persists a committed command and the intent to start its workflow; dispatcher retries workflow start |
| Temporal | Local Temporal dev service + Python SDK | Own the long-running transfer lifecycle | Stores workflow history while the local container exists, coordinates retries and schedules activities independently of browser connectivity |
| Worker | `services/worker` | Run durable background work outside the API/browser process | Claims outbox rows, starts workflows, executes activities and reconnects/requeues after local Temporal restarts |
| Ledger port and adapter | `shared/banking/ports.py`, `shared/banking/adapters/postgres_ledger.py` | Separate financial workflow logic from the current ledger implementation | The current synthetic adapter books the demo debit and transaction inside a database transaction; a future institution adapter can implement the port |
| Policy-decision telemetry | `shared/policy_decisions.py`, API ingestion and PostgreSQL | Make decisions from existing enforcement owners observable without centralizing authority | Validates a privacy-minimizing event contract, accepts authenticated Agent Runtime events and serves tenant-scoped operational metrics; telemetry is fail-open and separate from the financial audit chain |
| Migration/bootstrap | `shared/migrate.py` + `migrate` service | Prepare both fresh and existing databases | Applies additive schema/role setup before MCP, API and worker are started |

### Assistant execution ownership

The assistant runtime is composed from focused policy and execution modules. Preserve these ownership boundaries when adding capabilities:

- `shared/contracts/registry.json` owns intent, capability, presentation, input/output, authorization, effect, idempotency, timeout and retry declarations. Do not duplicate those declarations in prompt-specific routing tables.
- `shared/conversation_resolution.py` is the single deterministic-first contextual resolver. `shared/contracts/decision_routing.json` configures profiles for offers, pending tasks, navigation destination/confirmation, contact selection, active topics and the latest completed read-only result; profiles select strategies and allowed outcomes but do not duplicate the algorithm. It returns `NO_CONTEXT`, `DETERMINISTIC` or `NEEDS_INTERPRETATION`. The uncertain path is the existing structured assessment call, not a second dialogue-classification call. A completed result may remain available as bounded interpretation context without reopening its execution lifecycle; any follow-up is planned and validated as a fresh task. `task_interpretation.py` expresses the contextual relationship and typed semantic tasks; `task_planner.py` validates them against registered intents and compiles capability arguments. The model does not choose arbitrary backend endpoints.
- `capability_execution.py` is the final OCCF boundary for MCP reads. Every path—model-backed planning or deterministic demo execution—must use the same validated executor.
- `frontend_action_lifecycle.py` owns snapshot-recovery authorization. The AG-UI and stream adapters may encode an approved action, but must not reimplement its effect, idempotency or reservation policy. UI-state-only actions require registered idempotency and schema validation; transfer-draft actions additionally require an exact pending server reservation.
- `streaming.py` owns event normalization and transcript reconciliation, not business authorization. `agui.py` owns protocol/server composition, not a second copy of capability or navigation policy.
- `demo_chat.py` is a bounded diagnostic fallback for the direct `/api/chat` endpoint. It is not a parallel implementation of the primary CopilotKit workflow and cannot prepare a browser transfer draft.
- `shared/pending_task.py` carries typed pending interaction state. Pending tasks, assistant offers, selections and active topics remain distinct context types even though the shared resolver handles them consistently.
- `shared/knowledge/catalogue.json` owns the authored learning corpus. Academy chat summaries and the browse-first Knowledge articles are two presentations of the same article source; `knowledge_base.py` provides bounded lexical retrieval to the grounded response composer. This is not vector-database RAG.
- `shared/policy_decisions.py` defines normalized, privacy-minimizing policy-decision telemetry. Existing enforcement owners emit observations; the event contract does not grant authority or alter the operation outcome. Agent Runtime delivery to the API is authenticated and best-effort. The [Policy monitor](POLICY-MONITOR.md) workspace reads tenant-scoped operational events through `policy_monitor:read`; these records are deliberately separate from the hash-linked financial `audit_events` chain.
- `academy.py` owns concise deterministic education/personal-snapshot renderers; `scope_policy.py` owns customer-safe scope fallbacks; `agent.py` owns the model response-composition policy. Detailed article prose must not be copied into prompt-specific routing branches.

The contextual-resolution lifecycle is: restore eligible typed context → try only the profile-declared deterministic strategies → abstain on uncertainty/competition → include allowlisted semantic context in the existing structured assessment → validate the returned context reference/action/candidate → hand off to the existing task or domain owner. A new request or topic change proceeds through ordinary interpretation and planning. Context resolution never creates an OCCF capability, tool call, frontend action or financial authorization.

Keep orchestration modules as composition roots. Extract a responsibility only when it has a cohesive contract and can be tested independently; do not create a service or module for every small helper.

## Deployment topology

Compose runs **eight long-running services plus one one-shot bootstrap job**:

| Service | Responsibility | Host exposure |
|---|---|---|
| `web` | React static application and Nginx reverse proxy | `127.0.0.1:3000` |
| `copilot-runtime` | TypeScript CopilotKit Runtime | Internal Docker network only |
| `agent-runtime` | LangGraph, model adapters, MCP client and AG-UI endpoint | `127.0.0.1:8101` for local diagnostics; also internal network |
| `api` | Banking Core API and command boundary | `127.0.0.1:8000` by default; configurable host address/port |
| `mcp` | Read-only MCP banking capabilities | Internal Docker network only |
| `worker` | Outbox dispatcher, Temporal worker and activities | Internal Docker network only |
| `postgres` | Synthetic ledger and operational database | Internal Docker network only |
| `temporal` | Local Temporal dev service and Web UI | `127.0.0.1:7233` and `127.0.0.1:8233` |
| `migrate` | Additive schema and restricted-role bootstrap | No listening port; exits after success |

The backend Python services share `Dockerfile.backend` but run as separate processes with different environment variables and database permissions. Copilot Runtime has its own Node image and web has a Vite-build/Nginx image. Host bindings use loopback to avoid unintentionally publishing local demo interfaces on a LAN. MCP and Copilot Runtime are not published as host ports.

Startup dependencies are deliberate:

1. PostgreSQL becomes healthy before migration runs.
2. MCP, API and worker wait for migration to finish successfully.
3. Agent Runtime waits for MCP; its graph requires the capability server.
4. Copilot Runtime waits for Agent Runtime.
5. Web waits for API and Copilot Runtime.
6. Worker waits for Temporal. API command acceptance does not depend on Temporal being continuously available because the PostgreSQL outbox is the retry source.

## Primary assistant path, step by step

1. The customer enters a message in the ORAI chat component within the React app.
2. CopilotKit React sends the turn to the TypeScript Copilot Runtime through Nginx.
3. Copilot Runtime calls the registered `oraiflow_agent` over AG-UI and a service-to-service token.
4. Agent Runtime runs the LangGraph graph. The AG-UI graph is created once during FastAPI lifespan and uses a PostgreSQL `AsyncPostgresSaver` checkpointer with its restricted database role.
5. For a banking read, LangGraph calls one of its approved MCP tools using the MCP client. MCP independently derives the configured demo identity and queries through the read-only PostgreSQL role.
6. Before `render_account_summary` or `render_transaction_list` can reach the browser, the graph requires a current-turn result from the corresponding MCP read. If the model requests a component first, the graph schedules the required read and invokes the model again only after the tool result is available. Component fields and values are validated, titles are canonicalized and financial props are overwritten from the MCP result.
7. A connector exception becomes a typed `connector_error` result. The graph stops before another model call and returns a customer-safe unavailable message; it does not ask the model to infer missing financial data. Display-only components use CopilotKit `followUp: false`; actual browser actions retain their follow-up behavior.
8. The graph streams assistant events or returns a frontend action. CopilotKit executes registered `useFrontendTool` handlers in the browser and sends action results back in the next AG-UI run.
9. The app accepts only validated/allowlisted frontend actions. Navigation, account selection/filter changes and opening an editable transfer draft are presentation behavior, not financial authorization.

The frontend publishes current workspace and selected-account information through `useAgentContext`. This is read-only presentation context and must never be treated as an identity claim or authorization. Generative UI account/transaction values are bound to schema-validated MCP results from the current turn; model-authored financial values and titles are not the data source of truth. This contract currently protects the registered account and transaction display components, not every possible free-text financial assertion.

The TypeScript runtime uses `InMemoryAgentRunner`, so its runner/route state is process-local. The Agent Runtime also keeps a process-local transfer-draft idempotency reservation keyed by the stable Agent Turn ID; the at-most-one-active-draft admission lock is scoped to the actual AG-UI conversation `thread_id`. The AG-UI graph boundary attaches that ID to graph-local state, and demo transfer sub-states must preserve it. Direct graph callers without a thread ID may derive an isolated conversation scope from the first stable customer-message ID; if neither a thread ID nor a stable root message ID is available, a new transfer fails closed. There is no shared default thread. A browser snapshot may corroborate an open draft only when its exact workflow/action pair is present in the same conversation's runtime-owned transcript; uncorrelated UI state cannot create a reservation or block another request. A new-turn block is ordinary customer-facing text, never a replay receipt for an earlier browser action. The Docker Compose demo runs one Agent Runtime worker. Replace the process-local reservation with shared durable storage before deploying multiple Agent Runtime workers or replicas. LangGraph checkpoints persist graph state for reused thread IDs, but there is no durable customer-facing thread catalogue or history browser in this release. The runtime is scoped to one fixed demo user, not a production multi-user session model.

## Retained direct API diagnostic path

`POST /api/chat` on the Banking Core API forwards a direct request to Agent Runtime's `/api/chat` endpoint using `AGENT_RUNTIME_INTERNAL_TOKEN`. The customer UI does not call it for normal chat. It remains useful to isolate read/model/agent/MCP behavior from CopilotKit/AG-UI/frontend integration behavior and is exercised by `scripts/smoke.sh`. The deterministic no-model fallback is isolated in `services/agent_runtime/demo_chat.py`; it provides limited read-only diagnostic examples and does not synthesize frontend actions or transfer drafts. Transfer preparation uses the primary Contacts-aware CopilotKit flow. This diagnostic provider is intentionally not a second implementation of the primary task planner or transfer workflow.

The direct path has no CopilotKit frontend-tool lifecycle. It carries request history in the payload; the primary AG-UI graph/checkpointer path is separate. In direct LLM mode the helper builds its graph for that request, while the normal AG-UI runtime reuses the graph initialized during process startup. Retain this distinction when comparing latency or behavior between the two paths.

## Read-only MCP capabilities

The Agent Runtime exposes seven registered read-only MCP capabilities:

- `list_customer_accounts`
- `get_account_balance(account_id)`
- `get_recent_transactions(limit)`
- `analyze_customer_transactions(...)` — bounded transaction filters, aggregation, grouping and recurring-inflow screening using the authenticated read scope
- `search_contacts(name_query)` — searches only the authenticated customer’s saved contacts and returns name, bank, masked account reference, currency and status; email and phone are excluded from the model-facing result.
- `get_customer_loan_overview` — returns illustrative loan terms/repayment data only when `DEMO_LOAN_ENABLED=true`; it is disabled by default and must not be described as a verified real credit agreement.
- `get_customer_financial_health_overview` — returns the registered recorded-leverage indicator, not a credit-bureau score.

The interpretation model is not given executable MCP tools during the assessment call; the Agent Runtime maps validated intents to registered operations and invokes the MCP client. The MCP tools derive the local demo customer from server configuration; the model cannot pass a customer or tenant identity. MCP uses `oraiflow_mcp_reader`, which has `SELECT` on `accounts`, `transactions`, `contacts`, `demo_loans` and `demo_loan_installments` only. Contact records are synthetic demo beneficiaries and their masked references do not prove the existence or ownership of a live external bank account. Agent Runtime does not receive the Banking Core `DATABASE_URL`; the checkpoint connection is restricted to `oraiflow_agent`.

## Financial command and transfer lifecycle

The agent has no preview, approval, transfer-confirmation or financial write tool. A transfer is committed through the separate customer application and Kernel API:

1. For chat-initiated beneficiary selection, Agent Runtime searches Contacts through MCP. A unique match is bound to the draft; multiple matches require an explicit customer choice. The source account must be selected in the workspace or named explicitly; the agent never defaults to the first account.
2. The agent proposal may prefill an editable UI draft with the canonical `beneficiary_contact_id`. It is untrusted presentation state.
3. The customer reviews/edits the form and requests a preview from the Banking Core API.
4. The Kernel derives demo identity/tenant, rechecks contact ownership/status and canonical name when a contact ID is supplied, validates account ownership and policy, then persists an expiring Action Preview.
5. The preview stores the exact normalized payload—including the beneficiary contact ID—and an HMAC-protected digest/policy context.
6. The customer reviews the displayed details and explicitly confirms the preview and demo challenge.
7. The API reloads the stored preview, verifies digest, ownership, contact binding, expiry and single-use status, then revalidates policy under database locking.
8. Approval, command, hash-linked audit events and outbox event are committed atomically in PostgreSQL.
9. The worker claims the outbox event and starts a Temporal workflow with a stable workflow ID.
10. A Temporal activity invokes `LedgerPort`; `SyntheticPostgresLedgerAdapter` debits the synthetic account, books the transfer transaction and records reconciliation in one PostgreSQL transaction.
11. The UI polls command status. After settlement, the assistant can read the booked transaction through MCP.

The normal command lifecycle is `PENDING` → `EXECUTING` → `SETTLED`. A deterministic local rejection becomes `FAILED`. An outcome that remains uncertain after automatic retries becomes `REQUIRES_RECONCILIATION`; the UI warns against duplicate submission. Temporal retries do not provide exactly-once semantics for a future external rail: a real institution adapter must provide downstream idempotency and reconciliation.

## Data and persistence

| Data | Location | Persistence |
|---|---|---|
| Synthetic ledger, Contacts catalogue and Banking Core state | PostgreSQL `postgres-data` volume | Persists across container restarts and normal `docker compose down` |
| LangGraph checkpoints | PostgreSQL schema `oraiflow_agent` | Persisted by the restricted checkpoint role |
| MCP reads | PostgreSQL role `oraiflow_mcp_reader` | SELECT-only on accounts, transactions, contacts and illustrative loan tables |
| Temporal development history | `/tmp/temporal.db` inside Temporal container | Disposable when the Temporal container is recreated |
| Theme, font size, density, default page, reduced motion, banner artwork and banner visibility | Browser local storage | Browser-local presentation settings; banner hidden by default |
| Personal profile values | PostgreSQL `customer_profiles` | Server-stored under immutable demo user/tenant IDs |

Do not use `docker compose down -v` as a normal stop or upgrade command; it removes the PostgreSQL named volume.

## Overview cash-flow activity

The Overview visualizes booked cash movement rather than reconstructing historical account balances from current balance snapshots. `CashFlowTrend` groups each business-timezone calendar day into inflows and outflows, and reports period totals, net movement and transaction count. The 7D, 14D and 30D selectors are inclusive rolling windows ending on the current business date; the API exposes the configured `ORAI_BUSINESS_TIMEZONE` as the non-secret `business_timezone` setting so the browser uses the same date boundary as transaction analysis.

Account-specific charts include only that account. The all-accounts chart includes every account returned by the Overview endpoint and keeps currencies in separate series; it does not apply implicit foreign-exchange conversion. Only transactions with `BOOKED` status are plotted. If a day has offsetting inflows and outflows, both remain visible even when net movement is zero. Current account balances remain separate current-state values; these charts are activity views, not a historical balance ledger.

## Deliberate limitations

- Identity is a fixed local demo user/tenant; there is no OIDC login or production tenant resolution.
- MCP/service tokens are static development bearer tokens, not OAuth 2.1 authorization.
- The visible confirmation challenge is not real SCA.
- All banking data is synthetic; no live bank adapter, core banking connection or payment rail exists.
- Contacts are synthetic saved beneficiaries for local contract testing, not verified external payees. Cards is a UI preview only; card servicing/transactions are not implemented.
- Temporal is the local development server with disposable history, not a production deployment.
- Audit events are trigger-protected and hash-linked, but not an independent WORM archive.
- Model data redaction is a baseline, not complete DLP or prompt-injection protection.

See [Security boundaries](SECURITY-BOUNDARIES.md) before connecting external systems.


## Universal capability contract framework

The ORAIflow Capability Contract Framework (OCCF) is the canonical contract boundary for every agent-facing MCP tool, frontend action and GenUI renderer, plus separately declared Banking Kernel operations. The language-neutral source is `shared/contracts/registry.json`; Python validates against it and TypeScript/Zod validators are generated from it. The registry separates intents (what the customer wants), capabilities (bounded operations), presentations (approved renderers) and Kernel operations (authoritative financial APIs).

Every capability follows the same lifecycle: resolve → validate input → establish trusted context → check preconditions → execute under declared effect/timeout/retry semantics → validate output → attach provenance/scope/freshness and trace evidence → resolve presentation → complete. MCP and frontend capabilities return a standard versioned result envelope with distinct `SUCCESS`, `EMPTY`, `PARTIAL`, `INVALID_INPUT`, `REJECTED`, `UNAVAILABLE` and `INVALID_RESPONSE` outcomes. Kernel operations have their own typed HTTP request/response contracts and remain explicitly non-agent-callable.

Registry loading checks schema validity and cross-references. Automated conformance tests verify that every declared MCP tool, frontend action, presentation renderer and Kernel route exists in source. A capability cannot be added only by writing a tool function: its schemas, authorization declaration, effects, retry semantics, evidence, failure message, presentation/intent links and tests must also be registered.

This framework does not grant authorization or prove source truth. MCP still derives identity and enforces read capability; frontend handlers enforce application allowlists; the Banking Kernel independently enforces financial policy, customer approval and command rules. The current source registry and lifecycle are explained in [Capability Contracts](CAPABILITY-CONTRACTS.md). The current intent-by-intent semantic-input inventory is documented in [Semantic Contract Coverage](SEMANTIC-CONTRACT-COVERAGE.md); that inventory is generated from the registry and makes explicit where richer slot/evidence definitions are still absent.


## Audit event money representation

Audit events retain the original immutable JSON detail, including monetary integer fields such as `amount_minor`, and the associated currency code. The API returns that stored detail unchanged as part of the hash-linked event. The Controls & audit UI formats a recognized `*_minor` field as a currency amount when a valid sibling or parent currency is present; it does not rewrite, round-trip or alter the persisted event. If the currency is absent or invalid, the UI labels the integer explicitly as minor units rather than guessing a currency. For the demo ledger's two-decimal minor-unit convention, `amount_minor: 5000` with `currency: EUR` is displayed as `€50.00`, while the hashed audit detail remains `5000`. See [Audit trail](AUDIT-TRAIL.md).
