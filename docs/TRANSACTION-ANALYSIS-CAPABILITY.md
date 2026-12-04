# Transaction analysis — OCCF capability

**OCCF registry:** `1.5.33`

**Intent contract:** `TRANSACTION_ANALYSIS` `1.4.0`
**Capability contract:** `banking.transactions.analyze` `1.3.0`

## Purpose and ownership

`TRANSACTION_ANALYSIS` adds read-only analysis to the existing ORAIflow interpretation → OCCF planner → MCP path. It is not a separate analytics service, query engine, router or interpretation layer.

The model interprets the customer's analytical objective and proposes semantic fields. The deterministic planner validates those values against the registered OCCF contract, recovers omitted fields only from registered current-turn evidence, applies declared defaults and compiles the operation. Shared `semantic_concepts` ensure that incoming activity, recurring-income screening and historical transfer wording are available consistently to candidate discovery and slot evidence. Weak keyword matches can surface a candidate for the interpreter but cannot independently trigger a read. MCP derives customer and tenant identity from authenticated server context, checks `transactions:read`, applies parameterized filters and computes per-currency aggregates. The final customer response is formatted from the validated capability result.

| Owner | Contract / component |
|---|---|
| Intent | `TRANSACTION_ANALYSIS` (`agent_assisted`) |
| Capability | `banking.transactions.analyze` |
| MCP tool | `analyze_customer_transactions` |
| Permission | `transactions:read` |
| Effect | Read-only and idempotent |
| Result mode | Grounded explanation from the validated result envelope |

The existing recent-transaction list/detail capabilities and presentations remain separate. Analysis is one generic capability, not a phrase-specific route for each question.

## Semantic inputs

| Field | Meaning | Registered behavior |
|---|---|---|
| `period` | Date range | `last_7_days`, `last_30_days`, `last_60_days`, `last_90_days`, `last_365_days`, `last_calendar_year`, `today`, `yesterday`, `this_week`, `this_month`, `last_month`, `year_to_date`, `all_available`; “last year” and “previous calendar year” resolve to the previous complete calendar year, while “past year”, “last 365 days”, “last 12 months”, “last twelve months” and “over the last 12 months” resolve to a rolling 365-day window; “last 3 months” and “past three months” resolve to a rolling 90-day window; `today` and `yesterday` are customer-local calendar days; ordinary activity defaults to 30 days, recurring-inflow screening to 365 days, and an unqualified month-by-month request to 90 days |
| `flow` | Direction | `all`, `inflows`, `outflows`; spending, purchases and money sent resolve to outflows; received money, income and salary resolve to inflows |
| `measure` | Statistic | `sum`, `average`, `count`, `transactions`; defaults to sum |
| `group_by` | Breakdown | `none`, `merchant`, `category`, `account`, `month`; defaults to none except recurring-inflow screening defaults to recorded-description grouping |
| `analysis_mode` | Analysis purpose | `activity`, `recurring_inflows` or `net_cash_flow`; recurring-inflow wording invokes screening, not proof of salary; net cash flow is a signed all-direction aggregate |
| `transfer_scope` | Categorized transfers | Ordinary income and spending exclude recorded `TRANSFER` rows; historical money-sent questions select only recorded `TRANSFER`-category outflows; “include transfers” adds those rows to another analysis |
| `merchant_query` | Merchant/payer/description phrase | Literal, parameterized substring search against the recorded transaction description; not a canonical merchant identity |
| `category_query` | Spending category | Canonical registered category identifier; aliases are resolved through OCCF and matched exactly against the stored category |
| `account_name_query` | Account name | Literal substring search within accounts owned by the authenticated customer and tenant |

The registry owns one canonical category catalogue and its customer-language aliases. Thus “transport”, “transportation”, “transit”, “public transport” and “public transit” all resolve to `TRANSPORT`, not a merchant/description query. The same catalogue is consumed by the existing planner and enforced again at the MCP boundary. The MCP query compares the canonical category exactly, so an alias cannot silently produce a false empty result. Merchant and category filters are echoed in the validated result metadata so the deterministic response can name the filter the customer asked about, including for a zero-match result.

Historical questions such as “Did I send any money?”, “How much did I send?” and “How much did I send to John?” are read-only transaction analyses, not transfer-preparation requests. They map to outflows filtered to category `TRANSFER`, rather than merely including transfer rows in all spending. A name after “sent to” is a literal substring filter over the recorded transaction description. The demo ledger does not provide a verified external-beneficiary identity for those rows, so the response describes a description match and does not claim that the recipient was independently verified. “Include transfers in my spending” remains a different operation and does not become a transfer-only query.

Merchant and payer values are extracted through OCCF-registered text patterns. A small set of exact description terms explicitly declared by the same merchant extractor (currently `coffee`, which is present in the synthetic descriptions) can use the deterministic read path when the semantic request is otherwise unambiguous. Unknown merchant/payer values such as `Acme` remain on the contextual interpretation path. A likely one-character spelling correction (for example, `cofee` to `coffee`) also remains contextual and is accepted only when the registered extractor captures the exact customer token and the model-proposed normalized value differs by one insertion, deletion or substitution. The original token remains the evidence quote. This is a bounded semantic correction, not fuzzy database search; unrelated or multi-edit substitutions are rejected. A complete question retains this same fast path even when a recent result is available; only an elliptical follow-up requires recent-result resolution.

## Calendar-year and rolling-year analysis

`last_calendar_year` is the previous complete customer-local calendar year, from 1 January inclusive to 1 January of the current year exclusive. It is not interchangeable with `last_365_days`, which is a rolling 365-day window ending on the current customer-local date. “What was my total income last year?” therefore uses `flow=inflows`, `measure=sum`, `period=last_calendar_year`, and the default exclusion of recorded category `TRANSFER`. Generic income does not imply recurring-payroll screening; salary/payroll wording may additionally select `analysis_mode=recurring_inflows`, which is a pattern screen and not proof of employment or payer identity. “Last 12 months” is a rolling 365-day period, while “last year” remains the previous complete calendar year. The local demo fixture only spans approximately 63 days and contains no 2025 transactions when the reference date is in 2026; a zero result for calendar year 2025 is therefore a truthful empty result, not evidence that the income capability failed.


## Net cash-flow analysis

A personal question such as **“What was my net cash flow?”** is a read-only transaction-analysis request, not a request for Academy education. It compiles to `flow=all`, `measure=sum` and `analysis_mode=net_cash_flow`, with the ordinary 30-day default unless a period is specified. The aggregate preserves transaction signs: credits increase the result and debits reduce it. Aggregates remain separate per currency, with no implicit foreign-exchange conversion.

Recorded category `TRANSFER` rows are excluded by default to avoid counting movements between the customer's own accounts as external cash flow. If the customer explicitly asks to include categorized transfers, the result can include them but must say that the total may contain movements between accounts. The source category is not proof of account ownership, and uncategorized or misclassified movements cannot be reliably identified by this query. An explicit one-sided `flow=inflows` or `flow=outflows` is incompatible with `analysis_mode=net_cash_flow`; MCP rejects it rather than returning a one-sided amount labelled as net cash flow.

A general question such as **“Explain cash flow and how I can plan around bills”** remains Academy education. The routing distinction is personal historical calculation versus general explanation, not a phrase-only route that intercepts every use of “cash flow”.

## Month-by-month analysis

Phrases such as **“by month,” “by months,” “each month,” “every month,” “monthly,” “month by month”** and **“month-by-month”** select `group_by=month`. If the customer does not specify a date range, the registered conditional default selects `period=last_90_days` so the result can compare multiple calendar months. An explicitly requested date range takes precedence.

The capability computes a total for the selected window and separate monthly aggregates by currency. Monthly groups are returned in chronological order using the customer's configured business timezone. A month-by-month question should therefore produce a total plus a readable breakdown; it must not be reduced to a single ungrouped amount.

Month grouping is a deterministic SQL aggregation over `occurred_at`. It does not extrapolate a monthly average or forecast future spending. A partial first or last calendar month must be understood as a partial period, not a complete month's spending.

## Query and result guarantees

- Customer and tenant scope come only from server-side MCP identity; no customer ID or tenant ID is accepted as a model/browser argument.
- The MCP boundary checks `transactions:read`. The dedicated MCP database role has `SELECT` privileges on the transaction/account tables and no banking write authority.
- Filters are bound SQL parameters. Grouping expressions are selected from a static allowlist; customer/model text is never interpolated as SQL syntax.
- Date boundaries are calculated in `ORAI_BUSINESS_TIMEZONE` (sample default `Europe/Prague`). End timestamps are exclusive and current periods stop at the current customer-local date.
- Inflows are positive booked credits. Outflows are negative booked debits, reported as positive spend magnitudes. `all` preserves signed net movement.
- Aggregates remain separate per currency. There is no implicit FX conversion or cross-currency grand total.
- The default transfer exclusion covers recorded category `TRANSFER` for both inflow and outflow analysis. This avoids counting categorized internal transfers as income or ordinary spending. It cannot identify an uncategorized or misclassified own-account movement; source-ledger classification remains a data-quality dependency.
- Merchant grouping uses recorded descriptions; it does not establish a normalized merchant identity. Category filtering uses recorded category text; it does not classify an uncategorized transaction from its description.
- Pending, failed, reversed, cancelled and declined records are excluded.
- Summary metrics include count, sum and mean. Grouped output is capped at 100 rows. Truncation produces a `PARTIAL` outcome and `truncated=true`. A successful zero-match analysis remains a successful query with count zero and empty aggregate/group arrays. For recurring-income screening, the renderer explicitly says that no recorded incoming-payment transactions were found and therefore no salary/recurrence pattern can be assessed for that period; it does not imply income is absent outside the queried history.
- Row-level records are returned only for `measure=transactions`, within the validated limit of 1–100.

## Synthetic local activity

The local Compose demo can opt into an additional 28 stable-ID synthetic activity rows, bringing the intended base fixture from seven to 35 booked transactions over approximately 63 days. This gives the UX sample multiple months of coffee, transport and other categories. The migration is controlled by `DEMO_TRANSACTION_HISTORY_ENABLED`, defaults on only in local Compose and is disabled by default elsewhere. It is idempotent, but the additional analytics rows **do not modify or reconcile account balance snapshots**. See [Synthetic Demo Data Assumptions](DEMO-DATA-ASSUMPTIONS.md).

These records improve the breadth of local analytical demonstrations; they are not real financial history, do not validate real customer data completeness and must not be used for balance reconciliation or production financial conclusions.

## Supported customer examples

- “Did I receive any money in the last 30 days?” → 30-day inflow sum.
- “Did I receive any money in the last 60 days?” → rolling 60-day inflow sum.
- “Did I receive any money in the last 3 months?” → rolling 90-day inflow sum.
- “Did I receive any money yesterday?” → previous customer-local calendar-day inflow sum.
- “What was my total income last year?” → previous complete calendar-year inflow sum, excluding recorded `TRANSFER` rows.
- “What was my income over the past year?” and “How much did I earn over the last 12 months?” → rolling 365-day inflow sum, not a calendar-year sum. Categorized `TRANSFER` rows remain excluded by default.
- “How much did I spend on coffee this week?” → current Monday-to-date outflow sum filtered by recorded description `coffee`.
- “How much did I spend on coffee this month?” → this-month outflow sum filtered by recorded description `coffee`.
- “How much do I spend on coffee each month?” → 90-day outflow sum filtered by `coffee`, grouped by calendar month unless a different range is specified.
- “How much do I spend on coffee by months?” → the same monthly comparison; plural wording must not leak into the merchant filter.
- “Do I have any spendings on transport?” → outflow analysis filtered by recorded category `TRANSPORT`, not a merchant-description filter.
- “Show my average spending by category.” → outflow average grouped by recorded category.
- “Show incoming payments by month.” → inflows grouped chronologically by month.
- “What was my net cash flow?” → signed all-direction sum, with categorized `TRANSFER` rows excluded by default and each currency reported separately.
- After “How much did I spend on transport last month?”, “and coffee?” and “and grocery?” each retain the validated `outflows`, `sum` and `last_month` frame; only the merchant/category filter changes. Each follow-up schedules a fresh read.
- “How much did I spend from my Everyday account?” → account-name filter resolved only within authenticated customer scope.

A compound request that contains incompatible directions (for example, “Did I receive salary and send money?”) is not executed as one inflow or outflow query. The current planner asks which direction the customer wants first; separate multi-event result composition is not yet claimed. This prevents a model proposal from silently dropping one event or mixing income with recorded transfers.

These examples illustrate registered semantics; they are not an execution whitelist. Semantic discovery only surfaces a candidate. The model-backed path must still interpret the turn and the planner must validate the task before any capability runs. Strong transaction-analysis wording must not be preempted by weak Academy topic overlap; genuine general questions such as “Please explain budgeting and cash flow” remain Academy education.

## Acceptance and limitations

Automated regressions cover registered candidate discovery, Academy-route precedence, month-grouping/default-period compilation, category-vs-merchant extraction, authenticated owner/tenant filtering, parameterized SQL, chronological monthly grouping, per-currency aggregation, result metadata, customer-visible filter labels, empty results and partial outcomes. These are source/unit checks. The MCP test module uses a minimal SDK shim where necessary and does not replace live MCP/PostgreSQL acceptance.

The deterministic `LLM_PROVIDER=demo` path is not a semantic-quality test. Deployments should validate the configured model provider through the primary browser/CopilotKit/AG-UI path, Agent Runtime, MCP and PostgreSQL. The 35-row synthetic fixture is intended to exercise multi-month analytical UX; it does not establish comprehensive merchant identity, recurring-payment intelligence or a complete analytics product.

## Evidence recovery and response path

The runtime validates semantic values against the canonical OCCF field contract. If the model omits a bounded slot, an exact current-turn phrase from that field's `evidence_phrases` may restore the corresponding allowed value. Supported periods include rolling windows of 7, 30, 60, 90 and 365 days, the current calendar week (`this_week`), the current and previous calendar months, year-to-date and all available history. `this week` means Monday through the current customer-local date; `last 60 days` means a rolling 60-day window including today. Explicit registered phrases override model-proposed defaults; the ordinary 30-day default applies only when no period was requested. For example, “Did I receive any money in the last 30 days?” can recover `flow=inflows` and `period=last_30_days` even if those optional slots were omitted by the structured interpreter. Conflicting or absent evidence is not guessed; registered defaults apply only when the customer did not specify the field. For a `recent_result` continuation, field-specific evidence is carried with the validated prior frame across consecutive deltas. For example, “and coffee?” followed by “and grocery?” must retain the original date range, measure and direction while replacing only the category/description filter. The evidence quote for an inherited value must still be traceable to an earlier customer-authored message; prior tool arguments or a generic summary are not evidence.

For a single verified transaction-analysis task, the customer-facing summary is rendered directly from the validated capability result. The response-composition LLM is retained for multi-task turns and explanations that need synthesis. This keeps straightforward aggregates responsive and prevents a malformed second-stage prose envelope from discarding a valid transaction result.

A model-free read assessment is available when intent discovery returns exactly one high-confidence `TRANSACTION_ANALYSIS` semantic-phrase or semantic-concept candidate and every explicit selector is safely resolved. Concept routes provide semantic evidence, not execution authority; the transaction assessment still checks for conflicts and the planner still compiles only registered, validated values. A unique registered category alias is safe for the deterministic path because the planner converts it to the canonical category code and preserves the exact customer phrase as evidence. The existing merchant extractor can also mark an exact description term such as `coffee` as deterministic; it remains a `merchant_query`, never a `FOOD` category filter. An exact recipient after a historical-transfer concept remains a literal description filter. Unregistered merchant/payer values and likely spelling variants remain on the existing contextual path so bounded one-character spelling correction remains available. The path delegates to the existing canonical read assessment and OCCF planner; it does not accept keyword-only hints, ambiguous category combinations, multiple tasks or unsupported explicit grouping. The planner applies `group_by=none` when no grouping phrase is supplied. `by` and `per` are registered selector markers, so an explicit unsupported grouping is clarified rather than silently ignored.


## Shared financial language concepts

Incoming activity, recurring-income screening, historical outgoing transfers and ordinary outgoing spending are represented by compositional concepts in `shared/contracts/registry.json`. The same contract definitions participate in candidate discovery, semantic field evidence and deterministic planning. This prevents discovery phrases, slot vocabulary and cross-intent exclusions from drifting independently.

Examples include salary/payroll wording for recurring inflow screening and send/sent/transfer/transferred wording for historical transfer analysis. These read concepts are explicitly distinct from imperative transfer-preparation requests. A conflict between concepts—for example a single request asking about both incoming salary and outgoing transfers—does not take the single-query fast path. The deterministic planner repeats the conflict check after model interpretation and asks a focused clarification before scheduling a capability. The current implementation does not silently choose one direction or claim to compose independent results.

Concept matches are evidence only. They do not select a capability, provide executable arguments or authorize a transfer. The deterministic runtime still validates the resulting task against OCCF and the read-only capability contract.
