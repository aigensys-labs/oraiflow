# Policy Monitor and operational observability

Policy Monitor is a read-only, administrator-oriented workspace under **INTELLIGENCE**. It shows normalized observations emitted by ORAIflow's existing enforcement boundaries. It helps operators understand how those controls behave; it does not make authorization decisions or change an operation.

## Open and use the monitor

Open **INTELLIGENCE → Policy monitor**. Data loads automatically when the workspace becomes active, including when it is opened directly or selected as the default workspace. Use **Refresh** to request the current view again.

The monitor supports two time windows: the last 24 hours and the last 7 days. The summary cards and activity chart cover the selected window. The decision explorer can additionally be filtered by outcome and decision point; these filters narrow the event rows, not the window-wide summary cards or chart. Results are paginated.

Each decision row shows its outcome, decision point, policy and policy version, requested action, reason code, emitting owner and timestamp. When available, trace, thread, turn and workflow identifiers help correlate the decision with service logs or the related workflow.

## Understand the outcomes

| Outcome | Meaning |
|---|---|
| `ALLOWED` | This specific decision point permitted the operation. It does not mean a customer approved the action or that a payment was submitted. |
| `DENIED` | An authorization, input or contract rule rejected the proposal. A denial is not necessarily an attack. |
| `SUPPRESSED` | An idempotency or replay control prevented a duplicate or already-owned action. |
| `REQUIRES_INPUT` | The workflow needs customer clarification or a missing prerequisite. This is not a denial or an approval. |
| `ERROR` | An observed enforcement or connector path encountered an error. It is not automatically a security incident. |

Keep these outcomes separate when interpreting counts. In particular, clarification and replay suppression should not be combined with policy denials or described as attack attempts.

## Policy Monitor and Controls & audit

The two workspaces answer different questions:

- **Policy Monitor** shows operational decisions made by existing enforcement components, such as capability-contract rejection, transfer replay suppression and Banking Kernel policy decisions.
- **Controls & audit** shows financial command evidence and verifies the append-only, hash-linked audit trail.

Operational policy events are stored in the separate `policy_decision_events` table. They do not participate in the financial audit hash chain and are not a replacement for financial audit evidence.

## Coverage, privacy and access

Events are emitted only at instrumented decision points. Current coverage includes OCCF capability validation and execution, transfer draft prerequisites and replay controls, and Banking Kernel authorization, contract, preview and customer-confirmation decisions. This is an initial high-signal coverage set, not an exhaustive record of every branch in the application. An action that was never exposed to the model cannot be counted as a hypothetical blocked attempt.

The event contract records decision metadata and optional correlation identifiers. It excludes raw customer prompts, beneficiary names, account references, payment amounts and arbitrary context payloads. Agent Runtime delivery to the API is authenticated and best-effort; a telemetry outage must not change the underlying operation, and the normalized event is also written to Agent Runtime logs. Events emitted by the Banking Kernel are persisted by the API using server-derived identity.

The read endpoint is tenant-scoped and requires `policy_monitor:read`. The local demo grants this permission to its single synthetic identity for convenience. This is not production administrator authentication or role separation. Production deployments must supply verified identity and independently assigned administrator permissions. Retention, external aggregation, alerting and high-availability telemetry delivery remain deployment responsibilities.

For implementation ownership and event delivery details, see [Architecture](ARCHITECTURE.md) and [Security Boundaries](SECURITY-BOUNDARIES.md).
