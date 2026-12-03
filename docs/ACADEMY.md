# Academy

## Purpose

Academy is the conversation-first learning experience inside Intelligence. It is designed for short, practical exchanges with ORAI—not for displaying a full article in every chat answer. The customer can ask one question, continue with a curated suggested next question and explore the topic at their own pace.

Academy uses the existing ORAI assistant and Agent Runtime. It is not a second agent, a separate financial-data authority or a shortcut around OCCF.

## Topic ownership

The canonical starter topics are declared in `shared/contracts/registry.json` under `application_policy.academy_topics`. The concise chat explanations and suggested follow-up questions are authored in `shared/knowledge/catalogue.json`, one article per applicable topic. `scripts/generate_contracts.py` and `scripts/generate_knowledge.py` generate the browser metadata; the Agent Runtime reads the same authored source.

Academy currently covers:

- Budgeting and cash flow.
- Savings with purpose and liquidity.
- Principal, interest and APR.
- Credit scores and credit reports.
- Borrowing and affordability.
- ORAIflow's Financial Health indicator and leverage ratios.
- Reading transaction history, recorded categories and recurring-inflow screening.
- Choosing an emergency-fund target and keeping accessible reserves.
- Understanding how the demo ledger's stored transaction-category labels are used in analysis.

The Knowledge library contains the full explanations, examples and related topics. Academy should not reproduce those article sections as a wall of text. It uses the short `chat_summary` and offers a natural follow-up question. A longer article is linked only when a customer asks for a full guide, detailed steps or examples, or when more context is genuinely useful. The deterministic Academy response path recognizes explicit deep-dive requests such as “full guide”, “detailed steps”, “worked example” and “more examples”; ordinary questions stay in chat without a link.

## Personal-data boundary

General education does not require customer-specific financial claims. When a question asks about the customer's recorded Financial Health position or illustrative loan terms, the Agent Runtime must use the corresponding registered, authenticated read-only capability before explaining those facts. The model and authored Knowledge articles cannot supply balances, rates or payment status.

When a customer asks for their own transaction figures—including total income over a requested period—the registered `TRANSACTION_ANALYSIS` intent and `banking.transactions.analyze` capability take precedence over general Academy education. Academy content must not intercept a clear historical financial-data request, classify a single incoming entry as recurring salary, or invent amounts from examples. A salary/payroll question may request recurring-inflow screening, but the result is only a recorded-pattern signal and does not prove employment or payer identity. A personal “net cash flow” question is also a historical financial-data request and must use `TRANSACTION_ANALYSIS` with a signed all-direction calculation; general questions asking what cash flow means or how to plan a budget remain Academy education. The net calculation excludes recorded category `TRANSFER` rows by default to avoid double-counting categorized internal movements, and discloses when a customer explicitly includes them.

## Response style

Default to one focused paragraph (normally 40–90 words), with at most two short bullets when they improve clarity. Answer the immediate question, then offer one relevant follow-up. Do not automatically add a title, limitations section, long list of habits or Knowledge link. Personal snapshots are concise and include the important coverage limitation. If the customer also asks what a personal ratio means or what could change it, compose the most relevant authored explanation after the snapshot; do not replace the explanation with the same snapshot a second time.

A suggested next step is phrased as a contextual offer (for example, “Would you like me to walk through a repayment stress test?”), not as a standalone question appended to the answer. Short affirmative replies including “yes”, “yes please”, “yeah”, “yep” and “sure” confirm only the immediately preceding offer and retrieve its matching authored Knowledge section. A clear decline closes that offer; unrelated later “yes” messages must never resume a stale education task. The follow-up resolves to the owning article and section, rather than asking the model to guess what “yes” refers to.

The customer can open Knowledge independently for study-style reading. See [Knowledge](KNOWLEDGE.md) and [Response style](RESPONSE-STYLE.md).

## Education boundary

Academy content is general education, not personalized regulated financial, legal or tax advice. Credit-reporting, APR and consumer-credit rules depend on jurisdiction and product. ORAIflow does not retrieve bureau reports or guarantee credit-score or lending outcomes. The demo content and sample records are synthetic.
