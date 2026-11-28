# Knowledge library

## Product purpose

Knowledge is the browse-first reference library under Intelligence. It is a classical documentation/learning experience rather than a chat surface: customers choose a category, open an article, read sections and examples, then follow related topics. It complements Academy rather than replacing it.

- **Academy:** short conversation, practical explanation, guided follow-up.
- **Knowledge:** comprehensive article, examples, related concepts and self-paced study.
- **AI assistant:** general ORAIflow assistant for banking workspace questions and supported tasks.

## Single authored content source

`shared/knowledge/catalogue.json` owns Knowledge categories, article identifiers, titles, summaries, keywords, concise `chat_summary` text, follow-up questions, sections, examples and related-article relationships.

The browser catalogue is generated into `apps/web/src/generated/knowledge.js` by `scripts/generate_knowledge.py`. Do not edit the generated file directly. CI checks it with:

```bash
python scripts/generate_knowledge.py --check
```

The Agent Runtime reads the same catalogue through `services/agent_runtime/knowledge_base.py`. Academy uses each linked article's short `chat_summary`; the Knowledge page renders its long-form sections. This keeps the short and long representations aligned without maintaining two competing knowledge bases.


## Current article coverage

The authored catalogue currently contains four categories and ten articles:

- **Money management:** budgeting and cash flow; savings and liquidity; emergency-fund planning.
- **Borrowing and credit:** principal, interest and APR; credit scores and reports; borrowing and affordability.
- **Financial Health:** the ORAIflow recorded indicator; understanding leverage ratios.
- **Transactions:** reading transaction history; transaction categorization.

The transaction-categorization article describes the actual demo behavior: transactions carry a stored category label and analysis groups by that recorded value. The application does not currently run a machine-learning purchase classifier to verify or infer every category.

## Retrieval and answer grounding

The current retrieval implementation is deliberately small and dependency-free. It uses normalized terms, curated keywords, article titles and section overlap to rank a small number of matching article sections. It returns bounded excerpts and stable article links. The response composer receives those excerpts as educational context, together with validated task outcomes.

This is curated lexical retrieval with retrieval-augmented response context. It is **not** an embedding model, vector database or semantic search service. It has no separate service, index or background ingestion pipeline. The modest catalogue does not currently justify introducing those operational components.

Recent customer turns are included in the retrieval query so a short follow-up such as “what about the fees?” can retain the preceding topic. Retrieval is bounded and returns no content for unrelated prompts. Knowledge can explain general concepts and ORAIflow behavior, but it is never evidence for balances, transactions, account ownership, credit scores, loan terms or whether a payment occurred. Customer-specific facts must come from validated registered capabilities. When an answer includes a Financial Health snapshot, the response composer may add one relevant Knowledge explanation; the customer snapshot remains the only source for personal amounts and ratios.

## Link policy

The Agent Runtime should answer directly by default. It may add one link to the relevant Knowledge article when the customer explicitly asks for a guide, detailed steps, examples or deeper reading, or when a concise chat response cannot responsibly cover the requested detail. It must not append links routinely or invent article paths.

The supported internal link format is:

```text
[Read more in Knowledge: Article title](/?workspace=Knowledge&article=article-id)
```

The scripted Academy path adds this link only for an explicit deep-dive request (for example, a full guide, detailed steps, a worked example or more examples). The model-composed path follows the same relevance policy using retrieved article context. A routine short explanation has no Knowledge link footer.

The browser accepts only app-local Knowledge links whose article identifier matches the safe slug format. Unknown external URLs and malformed links are not rendered through this mechanism.

## Content quality and governance

Each article should:

- State the concept plainly before introducing technical terminology.
- Distinguish general concepts from jurisdiction-, provider- or product-specific rules.
- Include an illustrative example only when it clarifies the concept, clearly labelled as illustrative.
- Link to related articles that genuinely extend the subject.
- Avoid implying ORAIflow has a live bank, credit-bureau or regulatory data connection.
- Avoid personalized recommendations or guarantees.

When adding an article, update `shared/knowledge/catalogue.json`, map it to an Academy topic only when a genuine conversational topic exists, run the generator, and add retrieval/UI tests. Do not duplicate its prose in prompts, navigation code or an independent Academy catalogue.

## Current limitations

The curated follow-up questions on each article are included in Academy topic matching, so a selected follow-up resolves back to the owning topic instead of relying on a new free-form phrase rule. Personal-data follow-ups still route through their registered authenticated read capability. The catalogue contains curated articles, not an unrestricted web knowledge source. Retrieval is lexical and can miss paraphrases or ambiguous references; it should not be described as full semantic RAG. Content updates require a normal source change and application rebuild. There is no customer-specific document ingestion or vector index.
