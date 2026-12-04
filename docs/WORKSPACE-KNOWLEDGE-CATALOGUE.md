# Workspace Knowledge Catalogue 1.2.0

## Contract ownership

Workspace identity, purpose, customer value, features, limitations and navigation aliases are declared in `shared/contracts/registry.json` under `application_policy.workspaces` and `application_policy.navigation`.

The OCCF registry is the source of truth. The frontend receives generated contract data through `apps/web/src/contracts.js`; `PageIntro` reads the same `WORKSPACE_CATALOGUE` used to describe workspace purpose/value. The Agent Runtime reads workspace metadata through `workspace_catalogue()` in `services/agent_runtime/workspace_knowledge.py`; `scope_policy.py` consumes its short explanatory responses during response-envelope finalization.

Chat descriptions use the registered purpose, customer value and at most one material limitation. The fuller feature and limitation catalogue remains available in the workspace UI and documentation. Add or amend workspace descriptions in the registry and its validation, not as another prompt-specific branch.

## Explanation versus navigation

These are different outcomes:

- **Explain:** “What is the Payments tab?” returns a short chat explanation based on its registered purpose, value and most important boundary. It does not navigate.
- **Explore:** “What can I do in Payments?” explains the registered capabilities and restrictions; the workspace UI and this catalogue hold the fuller feature list.
- **Navigate:** “Take me to Payments” invokes the registered frontend navigation capability and requires a successful browser receipt before the agent claims the workspace opened.

A read/list request uses a registered data capability only when the page contract describes that supported data operation. A generic capability-help answer must not replace a page-specific explanation.

## Registered workspaces

The current catalogue contains Overview, Accounts, Payments, Loans, Cards, Contacts, Activity, Academy, Knowledge, AI assistant, Controls & audit and Policy monitor. Each entry has a purpose, customer value, feature list and limitations. Academy is the conversation-first learning surface; Knowledge is the browse-first, long-form reference library. Policy monitor is an operational view of normalized enforcement decisions, distinct from the tamper-evident financial audit trail; see [Policy Monitor](POLICY-MONITOR.md) for its operator guide and limitations.

Loans are separate from Payments and deposit Accounts. A loan is a liability, never spendable balance or a transfer source. The Overview can surface its summary, while the dedicated Loans workspace contains its illustrative terms/schedule.

## Validation requirements

`shared/contracts/registry.py` verifies that:

- Every allowed navigation page has exactly one workspace catalogue entry.
- Aliases resolve only to registered pages.
- Every workspace has purpose, value, features and limitations.
- Catalogue versions are present.

Tests must verify both agent explanations and frontend usage against the same registry metadata.

The all-workspaces chat response lists registered area names compactly and invites a focused follow-up; it does not dump every workspace description into chat.
