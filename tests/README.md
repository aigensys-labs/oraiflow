# ORAIflow test guide

Initialize the Python environment once from the repository root, then run deterministic tests:

```bash
uv lock
uv sync --locked --group dev
uv run pytest -q
make quality
```

The suite covers OCCF registry/schema conformance, semantic interpretation validation, shared conversation resolution, planner compilation, task/workflow continuity, capability boundaries, transaction analysis, grounded result handling and backend policy. `tests/test_compositional_financial_analysis.py` verifies calendar-year versus rolling-year semantics, income/transfer separation, incompatible compound financial events, and multi-hop category follow-ups that preserve field-level source evidence. The contextual-resolution tests cover deterministic fast paths, intentional abstention to the existing interpreter, competing profiles, active context references, candidate membership and model-context allowlists. Frontend behavior tests use Node's built-in runner; run the registered frontend tests with the commands in CI or:

```bash
node --test apps/web/src/*.test.js
```

The frontend behavior suite is run with `npm test`; the production React/Vite bundle is validated separately with `npm run build` in CI. The CI workflow is the authoritative complete command list; a local partial run must not be described as the whole suite.

## Optional PostgreSQL tests

A PostgreSQL-specific JSONB test is skipped unless `TEST_DATABASE_URL` is set. Point it only at a disposable test database, never the application's `oraiflow` demo database. CI provisions PostgreSQL and runs the test with that service.

## Contract conformance

The registry is canonical at `shared/contracts/registry.json`. `tests/test_knowledge_documentation_alignment.py` also checks that the public route-priority table, all conversation-resolution profiles, registry/policy versions and factual loan-schedule guidance stay aligned with their machine-readable owners. These checks cover public documentation contracts, not customer-facing copy snapshots.

For compositional financial-analysis changes, run the focused plan-conformance set as well:

```bash
uv run --locked pytest -q tests/test_compositional_financial_analysis.py tests/test_semantic_concept_conformance.py tests/test_semantic_planner_regressions.py tests/test_task_interpretation.py tests/test_task_planner.py tests/test_mcp_transaction_analysis.py
```

This set compares normalized plans and verified period boundaries, not only intent-candidate presence. It checks that previous-calendar-year wording differs from a rolling 365-day window; incoming activity defaults to excluding recorded `TRANSFER` rows; conflicting inflow/outflow requests are stopped before capability scheduling; and each multi-hop filter delta retains only prior fields that still have evidence traceable to customer-authored messages.

After a contract change:

```bash
uv run --locked python scripts/generate_contracts.py
uv run --locked python scripts/generate_contracts.py --check
uv run --locked pytest -q tests/test_capability_registry.py tests/test_intent_contracts.py tests/test_contract_integration_inventory.py
```

Update the registry first, regenerate frontend metadata, implement the operation at its owning boundary, and test valid, invalid, empty, partial, authorization and provenance cases. See [Capability Contracts](../docs/CAPABILITY-CONTRACTS.md).

Run the focused shared-resolution and affected domain tests with:

```bash
uv run --locked pytest -q tests/test_conversation_resolution.py tests/test_navigation_confirmation.py tests/test_contact_resolution.py tests/test_task_interpretation.py tests/test_academy_guidance.py
```

This validates deterministic resolver behavior and contract wiring; it does not replace configured-provider multi-turn browser acceptance.

## Transfer ownership and replay regressions

The transfer replay contract is covered at three levels:

- `tests/test_transfer_replay_store.py` checks atomic per-turn idempotency, one-active-draft-per-thread admission, isolation between threads, terminal close behavior, pending/open retention and rejection of missing conversation identity.
- `tests/test_agui_transfer_owner_contract.py` checks the AG-UI adapter preserves the runtime thread owner and that browser snapshot recovery remains contract-driven and fail-closed.
- `tests/test_agent_component_contracts.py` exercises workflow continuation, a second request in the same thread, an unrelated thread, stale browser state, restart recovery, customer-visible block messages and replay barriers.

Run the focused set with:

```bash
uv run --locked pytest -q \
  tests/test_transfer_replay_store.py \
  tests/test_agui_transfer_owner_contract.py \
  tests/test_agent_component_contracts.py
```

The Agent component module requires the runtime dependencies declared in `pyproject.toml`; a local collection failure due to missing LangChain/LangGraph dependencies is an environment limitation, not a passing test result. The full GitHub Actions backend job collects the complete suite.

## End-to-end smoke paths

| Script | Path | Data impact |
|---|---|---|
| `./scripts/smoke-copilot.sh` | Browser-facing CopilotKit → AG-UI → Agent → MCP | Read-only |
| `./scripts/smoke.sh` | Banking API plus retained direct `/api/chat` diagnostic | Read-only |
| `./scripts/smoke-transfer.sh` | Kernel preview/approval → outbox → Temporal → synthetic ledger → audit/read-back | Creates a synthetic EUR 1.00 debit |

The customer UI uses the CopilotKit/AG-UI path. The direct `/api/chat` diagnostic is not a substitute for browser/provider integration testing.

## Behavioral acceptance

In addition to deterministic tests, evaluate paraphrased and multi-turn requests, unsupported requests, ambiguous inputs, empty/partial outcomes and failure paths through the configured customer-facing route. Keep held-out paraphrases out of model prompts and registry examples so that they measure generalization rather than memorization.

## Environment limitations

A passing unit/helper suite does not prove a live provider, browser, AG-UI, MCP, PostgreSQL or Temporal journey. When sharing test evidence, record the active `LLM_PROVIDER` and model, dependencies actually installed, database used, and which integration paths were not exercised. The default `LLM_PROVIDER=demo` is not semantically equivalent to a configured model-backed interpreter.


## Python code quality

Black is the canonical Python formatter. Ruff runs correctness-focused lint rules (including syntax-adjacent parser diagnostics and undefined-name checks); `compileall` is the explicit Python syntax-compilation check. CI checks Black formatting on Python files changed by a push or pull request, and runs Ruff, `compileall`, docstring coverage and tests across the repository. The existing v0.7.x tree still needs a one-time full formatting pass: maintainers should run `make format` and then `make quality` before declaring the complete legacy tree Black-clean. These tools are for maintainers; users running the Docker demo do not need a host Python installation.
