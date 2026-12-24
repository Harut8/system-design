# Payment System: Design Document

An interview-length design for the [payment system task](../tasks/payment-system.md). The volume
is small; the design is about **never charging twice, never losing a payment, and proving every
cent**.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Payments | 10M/day ≈ 120/s, peak ~2K/s | One well-run relational database handles it; no need for exotic storage. Pick for correctness. |
| Ledger entries | ~4-6 per payment (charge, fees, refunds, payouts) | ~50M rows/day; partition by time or account after a year or two. |
| External latency | PSP calls take 300 ms to 30 s, sometimes time out | Every PSP call can end in "unknown"; the design must handle unknown. |

The three ideas to name: **idempotency end to end, an explicit state machine, and a double-entry
ledger reconciled against the outside world.**

---

## 2. API

```text
POST /payments        {order_id, amount, currency, payment_method_token}
                      Idempotency-Key: <client-generated uuid>
                      → {payment_id, status: authorized | requires_action | failed | processing}
POST /payments/{id}/capture   {amount?}          Idempotency-Key
POST /payments/{id}/refunds   {amount, reason}   Idempotency-Key
GET  /payments/{id}
POST /webhooks/psp/{psp}                          signature-verified, idempotent by PSP event id
```

The client never sends card numbers: the PSP's hosted fields turn the card into a token in the
browser, which keeps our servers out of most PCI DSS scope.

---

## 3. Data model

```sql
payments          (payment_id PK, order_id UNIQUE, amount, captured_amount, currency, status,
                   current_attempt_id, version, created_at)
idempotency_keys  (key PK, request_hash, payment_id, response, created_at)  -- reject same key with a different body
payment_attempts  (attempt_id PK, payment_id, psp, psp_reference, psp_idempotency_key, status, raw_response)
                  -- psp_reference (e.g. PaymentIntent id) is saved before confirming; attempt_id also
                  -- goes in the PSP's merchant reference / metadata
payouts           (payout_id PK, seller_id, period, amount, currency, status, psp_reference,
                   UNIQUE (seller_id, period))   -- psp_reference: the PSP's payout id
refunds           (refund_id PK, payment_id, amount, status, psp_reference, psp_idempotency_key)
                  -- inserted under a lock on the payment row; total refunded ≤ captured_amount
psp_events        (psp, event_id) PK, payload, processed_at          -- webhook dedup
outbox            (id PK, topic, payload, created_at, published_at)

ledger_entries    (entry_id PK, transaction_id, account_id, amount_minor SIGNED, currency, created_at)
                  -- every transaction_id's entries sum to zero per currency; rows are never updated or deleted
accounts          (account_id PK, type: buyer_funds | psp_receivable | psp_fees | seller_payable | fee_revenue
                   | refunds | disputes | payouts_in_transit | cash, owner)
```

Amounts are integers in minor units (cents), never floats; the exponent comes from the currency
(JPY has none, KWD has three), not a hard-coded 100.

---

## 4. High-level design

```text
 Checkout ──▶ ┌─────────────┐  1 idempotency check   ┌──────────────┐
              │ Payment API │───────────────────────▶│ Payments DB  │◀── reconciliation
              └──────┬──────┘  2 write payment +     │ (payments,   │    exceptions
                     │           attempt (PENDING)   │  attempts,   │
                     │ 3 call PSP (psp_idem_key)     │  ledger,     │
                     ▼                               │  outbox)     │
              ┌─────────────┐                        └──────┬───────┘
              │ PSP adapter │◀── webhooks (signed) ──┐      │ outbox relay
              │ (Stripe,    │                        │      ▼
              │  Adyen...)  │──────▶ PSP ────────────┘   Kafka ──▶ orders, notifications, payouts, analytics
              └─────────────┘
 Daily: PSP settlement files ──▶ Reconciler ──▶ matches attempts & ledger ──▶ exceptions queue (humans)
 Scheduled: Payout service reads seller_payable ──▶ payouts row + ledger (in transit) ──▶ PSP payout
            ──▶ clear in transit
```

---

## 5. Deep dives

### 5.1 Idempotency end to end

1. The client generates an **Idempotency-Key** per checkout attempt and reuses it on retries.
2. The API inserts the key with a unique constraint and a hash of the request, in the same
   transaction as the payment and attempt rows. Same key and same body → return the stored
   response, or, if there is none yet (still running, or we crashed), the payment's current status.
   Same key, different body → 422.
3. `payments.order_id` is unique, so even two different keys cannot create two payments for one
   order. A retry with a new card under a new key returns the existing payment and adds a new
   attempt to it, only once the previous attempt has failed. It moves the payment back and
   inserts the attempt in one transaction: `UPDATE payments SET status = 'pending',
   current_attempt_id = $new, version = version + 1 WHERE payment_id = $p AND status = 'failed'
   AND version = $v`; 0 rows means another retry won, so return that one.
4. The PSP call carries **our** idempotency key per attempt, so a retried call to the PSP cannot
   create a second charge on their side.
5. Webhooks are deduplicated by `(psp, event_id)`, inserted in the same transaction as the change
   the event causes, so a crash mid-processing does not mark the event as done.

### 5.2 State machine and unknown outcomes

```text
created → pending ─▶ authorized ─▶ captured ─▶ (partially_)refunded
             │  │          │             └──▶ disputed ─▶ won | lost
             │  │          └──▶ voided | expired | capture_failed
             │  └──▶ requires_action (3-D Secure) ─▶ authorized | failed
             └──▶ unknown ─(query PSP / webhook)─▶ authorized | failed
pending ─▶ failed ─(new attempt, new card)─▶ pending
partially_refunded ─▶ disputed   (buyers often dispute after a partial refund)
```

- **Void** when the order is cancelled before shipping; no ledger entries, since nothing was
  captured. **Expired**: an authorization lasts only ~5-7 days for most online card payments, so
  capture-on-ship must capture (or re-authorize) before then; a **capture failure** moves the
  payment to `capture_failed` and the order to review.
- **Refunds** are only for captured payments (before capture, void or capture less). Each refund is
  a `refunds` row checked against `captured_amount` under the payment row lock, then sent to the
  PSP with its own key; a refund timeout is unknown, like a charge.
- **Abandoned 3-D Secure:** after a timeout, cancel the attempt at the PSP and, once the cancel
  succeeds, mark it `failed`, or the buyer can never retry with another card. If the PSP says it
  already succeeded, record that instead.
- **Disputes (chargebacks):** when the PSP pulls the funds, post psp_receivable −(amount + fee),
  disputes +(amount + fee); `won` reverses the amount (the dispute fee usually stays an expense),
  `lost` recovers it from the seller (seller_payable +amount, disputes −amount) or leaves it in
  disputes as the marketplace's loss.
- Before calling the PSP, commit the attempt as `pending`. Then call. A crash between the call and
  the result leaves `pending`, never "nothing".
- **Timeout = unknown, not failed.** PSPs cannot be queried by idempotency key. So we save the
  PSP's object id (e.g. the PaymentIntent id, created before confirming) and put `attempt_id` in
  its merchant reference / metadata; a sweeper looks `pending`/`unknown` attempts up by those after
  a delay, or replays the same request with the same key. Stripe keeps keys only ~24 h, so unknowns
  must be resolved well within that. Webhooks usually settle it first. Retrying with a new key
  could double charge.
- Transitions are conditional updates (`WHERE status = 'pending' AND version = $v`) and only move
  forward (the one way back is `failed → pending` for a new attempt, §5.1), so a late webhook that
  says "authorized" after we already recorded "captured" is ignored. A webhook updates the attempt
  it names; the payment follows only its current attempt, so a late "failed" for an old attempt
  cannot fail the payment while a newer attempt is in flight. A success on an attempt that is no
  longer current is voided or refunded, so the buyer is charged once.
- The status change, the ledger entries and the outbox event commit in **one database
  transaction**; the outbox relay then publishes `payment_captured` for orders and payouts.

### 5.3 Double-entry ledger

Every money movement is a transaction with entries that sum to zero (per currency). Capturing a $100 order with
a $10 marketplace fee and a $3 PSP fee:

| Account | Amount |
|---|---|
| psp_receivable | +97.00 |
| psp_fees (expense) | +3.00 |
| seller_payable (seller 42) | −90.00 |
| fee_revenue | −10.00 |

(Sign convention: debits positive, credits negative.) Balances are **sums of entries**, never a
mutable balance column updated in place; a cached balance can exist for speed but is rebuilt from
entries and checked. Entries are immutable: a mistake is fixed with a reversing transaction, so
the history explains itself to auditors.

### 5.4 Reconciliation

- Each day the PSP sends a settlement report: every charge, refund, fee and payout it processed.
- The reconciler matches each line to a payment attempt and ledger transaction by PSP reference
  and amount. Three outcomes: matched; **missing on our side** (we never recorded a charge the PSP
  made, for example a lost response) → create an exception and usually refund or record; **missing
  on their side** (we think we charged, they did not) → settlement files lag, so first query the
  PSP by reference; if it is still absent after T+2, post a reversing ledger transaction and open an
  exception. A captured payment is never rewritten in place.
- Also check that `psp_receivable` equals what the PSP says it owes us, as of the report's cutoff
  time (entries after the cutoff are timing differences, not exceptions), and cash received in the
  bank equals PSP payouts.
- Exceptions go to a queue for finance; nothing adjusts balances silently.

### 5.5 Payouts

A scheduled job computes each seller's `seller_payable` balance minus holds (dispute reserve).
Then, in **one transaction**, it inserts a `payouts` row (unique on `(seller_id, period)`) with the
amount fixed, and posts seller_payable +amount, payouts_in_transit −amount. Only after that commits
does it call the PSP's payout API with idempotency key = `payout_id` and `payout_id` in the payout's
metadata, and saves the PSP's payout id in `psp_reference`. A rerun finds the row and never
recomputes the amount, so it resends the same parameters or, for an old row (keys expire), first
looks the payout up by `psp_reference`, or by listing recent payouts and matching `payout_id` in
their metadata. This is the guard against the classic "paid everyone twice" incident. When the PSP
confirms, post payouts_in_transit +amount, psp_receivable −amount. A payout can still fail days
after "paid" (closed bank account): post seller_payable −amount against whichever account holds it
(payouts_in_transit, or psp_receivable if already cleared), so the money waits for the next run.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| PSP timeout | Attempt stays `unknown`; sweeper looks it up by the stored PSP id or merchant reference (keys expire in ~24 h); checkout shows "processing" |
| PSP outage | Route new attempts to a secondary PSP (if configured); existing payments untouched |
| Our crash after PSP charged | Attempt row is `pending`; webhook or sweeper completes it; reconciliation is the final safety net |
| Duplicate webhooks | Deduped by event id; transitions only move forward |
| Payout job rerun | The `payouts` row, unique per seller and period with a fixed amount, is written before the PSP call; the rerun reuses it and its key |
| Database failover | Synchronous replica; no acknowledged transaction lost (RPO 0 for this database) |

---

## 7. Security and compliance

- **PCI DSS:** card data goes from the browser to the PSP; we store tokens and the last four
  digits only. This removes most of the PCI burden.
- Refunds and payouts require role-based permissions; large or manual ones need a second approver;
  every action is in an append-only audit log.
- Changes to seller bank details are a fraud target: require re-authentication, notify the seller,
  and hold payouts for a period after a change.
- Encrypt payment data at rest; restrict production database access; keep records as long as
  financial regulations require.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | PSP-hosted checkout, payments table, idempotency keys, webhooks | Finance cannot explain balances |
| Growth | Double-entry ledger, outbox, daily reconciliation, refunds, scheduled payouts | PSP outages hurt revenue |
| Scale | Multiple PSPs with routing and retries, ledger partitioned by account, intraday reconciliation | |

What not to build yet: your own card processing, a distributed ledger database before a single
relational one is the bottleneck.

---

## 9. What changes by level

- **Mid:** idempotency keys, a payments table, webhooks.
- **Senior:** the state machine with "unknown", PSP idempotency, outbox in the same transaction,
  double-entry entries for a real example.
- **Staff:** reconciliation as the source of truth, payouts safety, multi-PSP routing, PCI scope,
  and the operational controls (approvals, audit, bank detail changes) that stop expensive mistakes.
