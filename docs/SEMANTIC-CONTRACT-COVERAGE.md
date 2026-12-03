# Semantic Contract Coverage

This inventory is generated from `shared/contracts/registry.json`. The registry remains the source of truth; this document is a review aid, not a second contract definition.

Current coverage: **3 of 17 intents (17.6%)** declare rich `semantic_inputs`.

A missing `semantic_inputs` entry does not automatically mean an intent is unsupported. Some simpler intents are governed by deterministic recognition, required/optional slots or entities, presentation preflight, or a registered resource. It does mean that their customer-meaning fields do not yet have the richer field-level evidence, allowed-value and default policy defined by `semantic_inputs`.

| Intent | Recognition | Response mode | Rich semantic fields | Required slots | Required entities | Optional slots | Optional entities | Primary/supporting capabilities | Presentation |
|---|---|---|---|---|---|---|---|---|---|
| `LATEST_TRANSACTION_DETAIL` | deterministic | — | — | — | — | — | — | `banking.transactions.recent` | `render_transaction_detail` |
| `RECENT_TRANSACTIONS` | deterministic | — | — | — | — | — | — | `banking.transactions.recent` | `render_transaction_list` |
| `ACCOUNT_OVERVIEW` | deterministic | — | — | — | — | — | — | —<br>Supporting: `banking.accounts.list`, `banking.accounts.balance` | `render_account_summary` |
| `ACCOUNT_TOTAL_BALANCE` | deterministic | — | `account_scope` | — | — | — | — | —<br>Supporting: `banking.accounts.list` | `render_account_summary` |
| `ACCOUNT_BALANCE` | deterministic | — | — | — | — | — | — | —<br>Supporting: `banking.accounts.list`, `banking.accounts.balance` | `render_account_summary` |
| `TRANSACTION_EXPLANATION` | agent_assisted | grounded_explanation | `transaction_selector` | — | — | — | — | `banking.transactions.recent` | `—` |
| `TRANSACTION_ANALYSIS` | agent_assisted | grounded_explanation | `analysis_mode`, `flow`, `group_by`, `measure`, `period`, `transfer_scope` | — | — | — | `merchant_query`, `category_query`, `account_name_query` | `banking.transactions.analyze` | `—` |
| `TRANSFER_PREPARATION` | agent_assisted | editable_transfer_draft | — | `amount` | `beneficiary` | `currency`, `source_account`, `source_account_preference` | — | `frontend.transfer.prepare_draft`<br>Supporting: `banking.accounts.list` | `—` |
| `SAVED_CONTACT_LOOKUP` | agent_assisted | grounded_explanation | — | — | `contact_name` | — | — | `banking.contacts.search` | `—` |
| `WORKSPACE_NAVIGATION` | agent_assisted | frontend_action | — | — | — | — | — | `frontend.workspace.navigate` | `—` |
| `ACCOUNT_SELECTION` | agent_assisted | frontend_action | — | — | — | — | — | `frontend.account.select` | `—` |
| `CLEAR_ACCOUNT_SELECTION` | agent_assisted | frontend_action | — | — | — | — | — | `frontend.account.clear_selection` | `—` |
| `LOAN_INFORMATION` | agent_assisted | grounded_explanation | — | — | — | — | — | `banking.loans.overview` | `—` |
| `FINANCIAL_HEALTH_EXPLANATION` | agent_assisted | grounded_explanation | — | — | — | — | — | `banking.financial_health.overview` | `—` |
| `ASSISTANT_CAPABILITY_HELP` | agent_assisted | registered_catalogue | — | — | — | — | — | — | `—` |
| `ACADEMY_EDUCATION` | agent_assisted | registered_resource | — | — | — | — | — | — | `—` |
| `WORKSPACE_INFORMATION` | agent_assisted | registered_resource | — | — | — | — | — | — | `—` |

## Shared semantic concepts

The registry also declares reusable `semantic_concepts`. A concept is a compositional language contract: every `all_of` phrase group must match at least one registered alternative, and every group represents an independent evidence dimension. Phrase duplicates or whole-phrase containment across groups are rejected, so one lexical span cannot satisfy two conditions. Any `none_of` phrase vetoes the match. Each matched concept can route to one or more registered intents and provide candidate semantic slot values.

The runtime uses this shared definition for discovery and slot-evidence repair. Concept matches are interpretation evidence, not execution authority. Registry validation enforces both directions of the concept-to-intent reference, validates routed slot values against the target intent's allowed values, and rejects stale or one-sided routes.

The deterministic transaction fast path also checks for incompatible concept slot values. If one customer message selects both incoming and outgoing activity, it does not silently select one direction or fill the conflict with a default; the message proceeds to contextual interpretation.

| Concept | Meaning | Routed intent | Candidate semantic fields |
|---|---|---|---|
| `FINANCIAL_INCOMING_ACTIVITY` | A question about money received or earned, routed to read-only transaction analysis. | `TRANSACTION_ANALYSIS` | `flow=inflows` |
| `FINANCIAL_RECURRING_INCOME` | A question about the customer's recorded salary, payroll or other recurring-income pattern. | `TRANSACTION_ANALYSIS` | `flow=inflows`, `analysis_mode=recurring_inflows` |
| `FINANCIAL_HISTORICAL_TRANSFER` | A question about outgoing transfers already recorded in transaction history; never a new transfer instruction. | `TRANSACTION_ANALYSIS` | `flow=outflows`, `transfer_scope=category_transfers_only` |
| `FINANCIAL_OUTGOING_ACTIVITY` | A question about spending or other outgoing cash activity already recorded in transaction history. | `TRANSACTION_ANALYSIS` | `flow=outflows` |
| `FINANCIAL_NET_CASH_FLOW` | Personal calculation of signed booked inflows and outflows over a period. | `TRANSACTION_ANALYSIS` | `flow=all`, `analysis_mode=net_cash_flow` |

## Recommended enrichment order

1. **Transfer preparation:** formalize amount, currency, beneficiary, source-account identity and source-account preference semantics. Preserve the current transfer workflow as the execution authority; semantic definitions must not grant payment authority.
2. **Workspace navigation and account selection:** define canonical workspace/account selectors, disambiguation behavior and safe defaults. Continue to derive executable action arguments from the UI contract and registry.
3. **Saved-contact lookup:** formalize the contact-name selector and ambiguity policy while keeping contact matching inside the authenticated MCP boundary.
4. **Loan and financial-health explanations:** define only question scope/selector fields that materially improve evidence retrieval; avoid empty or decorative semantic fields.
5. **Simple account/transaction reads:** add semantic fields only when user language actually changes query scope or interpretation; retain deterministic presentations where they remain clearer and safer.

## Contract design rules

- Semantic fields describe meaning, evidence and disambiguation—not tool or service routing.
- The Agent Runtime compiles validated semantic values into OCCF capability arguments.
- Every field with controlled values declares allowed values; defaults must have an explicit policy.
- Requiredness, optionality and entity scope must have one authoritative declaration. Do not duplicate a field in legacy slot/entity metadata and `semantic_inputs`.
- A semantic contract change requires registry validation, planner tests, representative language tests and an end-to-end UI outcome test.
