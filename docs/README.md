# ORAIflow documentation

This index describes the current product, operating model and technical contracts. The root [README](../README.md) introduces ORAIflow and provides the shortest local setup path. Version-specific announcements belong in GitHub Releases; this documentation focuses on capabilities and behaviour that remain useful between releases.

## Start here

- [Project overview and quick start](../README.md) — what ORAIflow is, what the demo includes and how to start it.
- [Zero-to-hero local guide](ZERO-TO-HERO.md) — complete setup, model connection, smoke tests and troubleshooting.

## Product capabilities and operations

- [Policy Monitor and operational observability](POLICY-MONITOR.md) — understand recorded enforcement decisions, dashboard metrics, outcomes and investigation correlations.
- [Transaction Analysis](TRANSACTION-ANALYSIS-CAPABILITY.md) — supported financial questions, date windows, filters, aggregation and result guarantees.
- [Transfer Workflow](TRANSFER-WORKFLOW.md) — recipient/account resolution, editable drafts, replay protection and customer-approval boundaries.
- [Loan Account](LOAN-ACCOUNT.md) — illustrative liability data, repayment schedules and education limits.
- [Financial Health Methodology](FINANCIAL-HEALTH-METHODOLOGY.md) — recorded-position calculations and label limitations.
- [Audit Trail](AUDIT-TRAIL.md) — financial command evidence, hash-chain integrity and customer-readable monetary details.
- [Academy](ACADEMY.md) — conversation-first financial education.
- [Knowledge](KNOWLEDGE.md) — browse-first articles and grounded retrieval.
- [Workspace Knowledge Catalogue](WORKSPACE-KNOWLEDGE-CATALOGUE.md) — purpose, features and limits of each workspace.
- [Customer Response Style](RESPONSE-STYLE.md) — concise, helpful and evidence-led assistant responses.
- [Synthetic Demo Data Assumptions](DEMO-DATA-ASSUMPTIONS.md) — sample data coverage and what it does not demonstrate.

## Architecture and contracts

- [Architecture](ARCHITECTURE.md) — service topology, responsibility boundaries, persistence and data flow.
- [Interpretation and Contract Flow](INTERPRETATION-AND-CONTRACT-FLOW.md) — end-to-end path from customer message through validation, planning, execution and response.
- [Interpretation Assessment](INTERPRETATION-ASSESSMENT.md) — model-facing schema, evidence, confidence and semantic limits.
- [Decision Routing Policy](DECISION-ROUTING-POLICY.md) — configured pre-assessment routes, task dispatch and contextual-resolution profiles.
- [Contextual Conversation Resolution](CONVERSATION-RESOLUTION.md) — the shared resolver, deterministic outcomes and the existing LLM interpretation fallback.
- [Capability Contracts](CAPABILITY-CONTRACTS.md) — canonical OCCF registry, schemas and capability lifecycle.
- [Shared Semantic Concepts](SEMANTIC-CONCEPTS.md) — compositional financial language concepts and their runtime consumers.
- [Semantic Contract Coverage](SEMANTIC-CONTRACT-COVERAGE.md) — generated inventory of semantic inputs and registered evidence coverage.

## Security, configuration and development

- [Configuration](CONFIGURATION.md) — environment variables, service settings, identity assumptions and persistence.
- [Security Boundaries](SECURITY-BOUNDARIES.md) — current controls, simulated controls and prerequisites for a real institution integration.
- [Developer Tools](DEVELOPER-TOOLS.md) — service diagnostics, logs, Inspector and timing.
- [Test Guide](../tests/README.md) — test commands, PostgreSQL setup and smoke-test data impact.
- [Contributing](../CONTRIBUTING.md) — ownership, validation and pull-request expectations.
- [Security Policy](../SECURITY.md) — private vulnerability reporting and sensitive-configuration rules.

## Product boundary

ORAIflow is a self-hosted reference implementation built around synthetic demo identity, records, credentials, SCA and a local ledger. It is not a bank, regulated payment product or production-ready financial service. Model interpretation, financial-data authority and consequential command authorization remain separate responsibilities. A component being present in source or a unit test passing does not establish live institutional readiness.
