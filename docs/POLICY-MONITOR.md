# Policy Monitor

## Purpose

Policy Monitor is the operational view of normalized decisions emitted by ORAIflow's existing enforcement boundaries. It is part of INTELLIGENCE and complements, rather than replaces, Controls & audit.

- **Controls & audit** presents financial command evidence and verifies the append-only, hash-linked audit chain.
- **Policy monitor** presents operational decisions such as capability-contract rejection, transfer replay suppression and Banking Kernel preview/approval outcomes.

The monitor does not make authorization decisions. Enforcement remains with the existing Agent Runtime, OCCF, transfer workflow and Banking Kernel owners.

## Event contract

`shared/policy_decisions.py` defines `PolicyDecisionEvent`. The event records a generated decision ID, UTC timestamp, decision point, policy ID/version, requested action, outcome, stable reason code and optional trace/thread/turn/workflow identifiers.

Outcomes are:

- `ALLOWED`
- `DENIED`
- `SUPPRESSED`
- `REQUIRES_INPUT`
- `ERROR`

The contract deliberately excludes raw customer text, beneficiary names, account references, payment amounts and arbitrary context payloads. Event actor and tenant are assigned by the receiving service, not by an Agent-supplied field.

## Delivery and persistence

Agent Runtime events are delivered to `POST /internal/policy-decisions` using the existing internal service token. Delivery is best-effort with a short timeout; an unavailable telemetry API must never change capability validation, replay suppression or a banking operation. The normalized event is also written to the Agent Runtime log so delivery failures remain visible to operators.

Banking Kernel decisions are persisted directly by the API using the server-derived tenant identity. Where a decision accompanies a transfer preview or acceptance transaction, telemetry insertion uses a savepoint so a telemetry write failure cannot abort the business operation.

Operational events are stored in the separate `policy_decision_events` table. They are not written into `audit_events`, and they do not participate in the financial audit hash chain. Retention and external log aggregation are deployment concerns and are not implemented by this local reference monitor.

## Initial coverage

The initial implementation records:

- OCCF read-capability executions that complete successfully, return an empty result or return a partial result.
- OCCF capability input-contract denials, connector-output contract rejections and validated capability-result rejections.
- OCCF connector execution failures after the declared retry policy is exhausted.
- Transfer draft precondition denials, clarification requirements, successful draft reservations, replay suppression and active-draft admission suppression.
- Transfer draft admission blocked by missing conversation identity.
- Banking Kernel operation authorization denials, input/output contract violations, transfer-preview approvals, policy rejections and internal failures.
- Transfer customer-approval acceptance, explicit SCA/confirmation denials, internal failures and idempotent command replay suppression.

This is an initial high-signal slice, not exhaustive event coverage for every branch in the application. A decision is counted only when an observable enforcement boundary emits it. The system cannot measure hypothetical tool calls that were never exposed to the model.

## API and access

- `POST /internal/policy-decisions`: authenticated Agent Runtime ingestion endpoint.
- `GET /api/policy-decisions`: tenant-scoped read endpoint with time window, outcome, decision-point and pagination filters.
- The read endpoint requires `policy_monitor:read`.

The local demo's single synthetic identity is explicitly granted this capability. This is not a production administrator role. Production deployments must replace the demo identity resolver with verified identity claims and a separately assigned administrator permission.

## Interpretation

A denial is not necessarily a security attack. `DENIED` records a policy or contract rejection; `SUPPRESSED` records replay/idempotency behavior; `REQUIRES_INPUT` represents a legitimate workflow clarification; and `ERROR` represents an enforcement/telemetry failure classification where emitted. Metrics must be segmented by decision point and outcome and must not be described as attack counts or proof of prevented fraud.
