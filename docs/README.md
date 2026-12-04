# ORAIflow documentation

**OCCF registry:** `1.5.33`

This index is the entry point for the stable documentation shipped with the source repository. The root [README](../README.md) introduces the project and local startup.

## Product, architecture and contracts

- [Architecture](ARCHITECTURE.md) — service topology, responsibility boundaries and data flow.
- [Interpretation and Contract Flow](INTERPRETATION-AND-CONTRACT-FLOW.md) — customer message through validation, planning, execution and final response.
- [Interpretation Assessment](INTERPRETATION-ASSESSMENT.md) — model-facing schema, evidence, confidence and semantic limitations.
- [Decision Routing Policy](DECISION-ROUTING-POLICY.md) — bounded pre-assessment routes, contextual resolution profiles and their owners.
- [Contextual Conversation Resolution](CONVERSATION-RESOLUTION.md) — the single policy-driven resolver: deterministic when unambiguous, existing LLM interpretation when uncertain, followed by deterministic context validation.
- [Capability Contracts](CAPABILITY-CONTRACTS.md) — canonical OCCF registry, schemas and capability lifecycle.
- [Shared Semantic Concepts](SEMANTIC-CONCEPTS.md) — compositional financial language concepts shared by discovery, evidence, multi-turn financial frames and planning.

## Customer and domain capabilities

- [Transaction Analysis](TRANSACTION-ANALYSIS-CAPABILITY.md) — direction, period, calendar-vs-rolling windows, merchant/category/account filters, compositional follow-ups and transfer exclusions.
- [Transfer Workflow](TRANSFER-WORKFLOW.md) — contact and source-account resolution, editable draft and approval boundary.
- [Loan Account](LOAN-ACCOUNT.md) — illustrative liability data and repayment education limits.
- [Financial Health Methodology](FINANCIAL-HEALTH-METHODOLOGY.md) — recorded-position calculations and label limitations.
- [Academy](ACADEMY.md) — concise, conversation-first financial education and controlled follow-ups.
- [Knowledge](KNOWLEDGE.md) — browse-first articles, shared content ownership and retrieval behavior.
- [Response Style](RESPONSE-STYLE.md) — standards for concise, helpful and evidence-led chat answers.
- [Workspace Knowledge Catalogue](WORKSPACE-KNOWLEDGE-CATALOGUE.md) — workspace purpose, navigation and application context.
- [Synthetic Demo Data Assumptions](DEMO-DATA-ASSUMPTIONS.md) — sample data coverage and what it does not prove.

## Operations, security and development
- [Release Notes v0.7.41](RELEASE-NOTES-v0.7.41.md) — Policy Monitor automatically loads on workspace entry.
- [Release Notes v0.7.40](RELEASE-NOTES-v0.7.40.md) — FastAPI/OpenTelemetry startup compatibility hotfix.

- [Zero-to-hero local guide](ZERO-TO-HERO.md) — setup, provider connection, smoke tests and troubleshooting.
- [Configuration](CONFIGURATION.md) — environment variables, service settings and persistence.
- [Security Boundaries](SECURITY-BOUNDARIES.md) — simulated controls, authority boundaries and prerequisites for real integration.
- [Audit Trail](AUDIT-TRAIL.md) — append-only event evidence, integer minor-unit storage and customer-readable formatting.
- [Policy Monitor](POLICY-MONITOR.md) — operational enforcement telemetry, decision events and correlation boundaries.
- [Security Policy](../SECURITY.md) — private vulnerability reporting and sensitive configuration rules.
- [Contributing](../CONTRIBUTING.md) — change ownership, validation and pull request expectations.
- [Developer Tools](DEVELOPER-TOOLS.md) — logs, Inspector, timing and diagnostic routes.
- [Test Guide](../tests/README.md) — test commands, database setup and smoke-test data impact.

## Important product boundary

ORAIflow is a self-hosted reference implementation built around synthetic demo identity, records, credentials, SCA and a local ledger. It is not a bank, a regulated payment product or a production-ready financial service. Model interpretation, financial-data authority and consequential command authorization remain separate responsibilities; a component being present in source or a unit test passing does not establish live institutional readiness.

