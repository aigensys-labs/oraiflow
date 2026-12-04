# Audit trail and customer-readable monetary details

## Stored evidence

The API writes append-only audit events to PostgreSQL. Event detail is part of the canonical hash payload and remains stored exactly as emitted by the operation. For transfer events, monetary details use integer minor units with an accompanying ISO currency code, for example:

```json
{
  "amount_minor": 5000,
  "currency": "EUR"
}
```

The stored value is not a decimal display amount. Under the demo ledger's two-decimal convention, `5000` represents `50.00 EUR`. The audit API returns the original JSON detail; it does not convert or mutate the hashed evidence.

## UI presentation

`apps/web/src/audit-details.js` converts recognized keys ending in `_minor` into readable currency amounts when a valid sibling or parent `currency` is available. The visible label drops the storage suffix (for example, `amount_minor` is labelled `amount`). Nested detail inherits a parent currency. When currency is absent or invalid, the value is rendered explicitly as minor units; the UI never guesses a currency.

This is presentation-only. It does not change the database, event JSON, event digest, API representation, transaction amount or banking calculations. Tests in `apps/web/src/audit-details.test.js` cover positive/negative values, nested currency inheritance and the no-currency fallback.

## Integrity boundary

The audit trail is append-only and hash-linked inside the local synthetic demo database. It is tamper-evident application evidence, not independent WORM storage, external anchoring or legal evidence. Operational enforcement observations are recorded separately by [Policy Monitor](POLICY-MONITOR.md); they are not part of this hash chain. Formatting a value in the UI is not a change to the signed/hash-linked payload.
