## System Design Task: Payment System

### Problem Statement

Design the payment system for an e-commerce marketplace. Buyers pay with cards and wallets
through external payment service providers (PSPs) such as Stripe or Adyen; sellers are paid out
later minus fees. Finance must be able to prove where every cent went.

Volume is modest; **correctness is everything**. The question tests idempotency, a payment state
machine across unreliable external calls, a double-entry ledger, and reconciliation.

---

### Functional Requirements

1. Charge a buyer for an order (authorize, then capture when the order ships).
2. Refund fully or partly.
3. Pay sellers their balance on a schedule, minus marketplace fees.
4. Show buyers, sellers and finance an accurate history of every money movement.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Payments | 10M/day, peaks of ~2K/s on sale days |
| Correctness | Never charge twice for one order; never lose a payment; every cent accounted for |
| Latency | Checkout payment call p99 under 3 s (PSP-bound) |
| Availability | Checkout 99.95%; payouts can run late but never wrong |
| Compliance | PCI DSS scope minimized; audit trail kept for 7+ years |

### Out of Scope

Fraud model internals, tax calculation, building a PSP or card network connection.

---

### What You Should Deliver

1. Requirements, numbers, API.
2. Data model: payments, attempts, ledger.
3. High-level design.
4. Deep dives:
   - Idempotency from the client button to the PSP call
   - The payment state machine when the PSP times out or answers late
   - A double-entry ledger, and why balances are derived from it
   - Reconciliation against PSP settlement reports
5. Failure handling, PCI and security, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/payment-system-design.md) · [Sagas, outbox, idempotency](../distributed-systems/06-distributed-transactions-sagas-outbox-idempotency.md) · [Transactions](../databases/05-transactions-and-concurrency.md) · [Trading platform](ibkr-trading-platform.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. The user double-clicks Pay and the network retries. *(One idempotency key from the client, stored with a unique constraint, reused on the PSP call.)*
2. The PSP call times out. Did the charge happen? *(Status unknown: look the charge up by the PSP object id or merchant reference stored before the call (PSPs cannot be queried by idempotency key, and Stripe keeps keys only ~24 h), or replay with the same key, or wait for the webhook; never blindly retry with a new key.)*
3. The PSP's webhook arrives before our own API call returns. *(State machine accepts transitions in any order and ignores ones that go backwards.)*
4. The daily settlement file shows a charge we have no record of. *(Reconciliation creates an exception; investigate, refund or record; never silently adjust balances.)*
5. Add a second PSP for redundancy. *(Routing per attempt, one payment with many attempts, ledger unchanged.)*

**Must answer (security, privacy, operations):**

- What card data touches your servers (ideally none: tokens only)
- Who can trigger refunds and payouts, and how those actions are audited
- How you would catch a bug that pays sellers twice

**Phase it (MVP → Growth → Scale):** MVP: PSP-hosted checkout, payments table with idempotency keys, webhooks. Growth: double-entry ledger, outbox, daily reconciliation, refunds and payouts. Scale: multiple PSPs with routing, ledger sharded by account, near-real-time reconciliation, automated exception handling.

Score yourself with the [rubric](README.md#scoring-rubric).
