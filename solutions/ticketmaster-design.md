# Ticket Booking (Ticketmaster): Design Document

An interview-length design for the [ticket booking task](../tasks/ticketmaster.md). The question
tests one pattern above all: **contention**, many buyers racing for the same few rows, plus the
overload that a popular on-sale brings.

---

## 1. Requirements and the numbers that matter

Functional: browse events, view a seat map, hold up to 8 seats for 10 minutes, pay, get tickets,
expired holds return to the pool.

Non-functional, in priority order:

1. **Never sell a seat twice.** Correctness beats availability for the booking path.
2. **Survive the on-sale spike.** 10M people in 5 minutes for 50K seats.
3. **Fast, fair-feeling experience** for the people who do get in.

The numbers that drive the design:

| Number | Value | What it decides |
|---|---|---|
| Arrivals at an on-sale | 10M in 5 min ≈ 33K/s, with a 10× spike in the first seconds | We cannot let all of them reach the booking path. Needs a waiting room. |
| Seats | 50K | At most ~50K successful holds. The write volume on the seat table is small. |
| Holds per second we can usefully serve | ~2-5K/s | One Postgres partition with conditional updates handles this; the bottleneck is reads and arrivals, not writes. |
| Seat map size | 50K seats × ~20 bytes ≈ 1 MB, ~100 KB compressed | Cacheable as one object per event; push diffs. |

The key insight to say out loud: **the write path is small, the arrival path is huge.** So the
design protects a simple, strongly consistent core with an admission layer in front of it.

---

## 2. API

```text
GET  /events?query=&city=&from=&to=&cursor=        search (served from a search index)
GET  /events/{event_id}                            event details
GET  /events/{event_id}/seatmap                    cached snapshot + version
GET  /events/{event_id}/seatmap/stream             SSE: diffs since version
POST /events/{event_id}/holds                      body: {seat_ids: [...]}
     Idempotency-Key: <uuid>                       → 201 {hold_id, expires_at} | 409 {taken: [...]}
DELETE /holds/{hold_id}                            release early (ACTIVE only; a PAYING hold ends via §5.3)
POST /holds/{hold_id}/checkout                     → {order_id, payment_client_secret}  (provider-hosted payment)
POST /webhooks/payments                            provider → us, signed
GET  /orders/{order_id}                            tickets once confirmed
```

During an on-sale, every booking call also needs an **admission token** issued by the waiting room
(see §5.2). Requests without one get `429` with a link back to the queue.

---

## 3. Data model

Postgres, partitioned by `event_id`. One event's seats live in one partition, so a hold is a
single-partition transaction. Hash partitions cannot give one event a partition of its own, so a
mega-event is placed through an app-level shard map (`event_id → database`); `LIST` partitioning
would also work.

```sql
CREATE TABLE seats (
  event_id        BIGINT      NOT NULL,
  seat_id         TEXT        NOT NULL,            -- "SEC101-ROW-F-12"
  price_cents     INT         NOT NULL,
  status          TEXT        NOT NULL,            -- AVAILABLE | HELD | PAYING | SOLD
  hold_id         UUID,
  hold_expires_at TIMESTAMPTZ,
  PRIMARY KEY (event_id, seat_id)
) PARTITION BY HASH (event_id);
CREATE INDEX seats_by_hold ON seats (event_id, hold_id);  -- checkout, webhook, sweeper

CREATE TABLE holds (
  hold_id     UUID PRIMARY KEY,
  event_id    BIGINT NOT NULL,
  user_id     BIGINT NOT NULL,
  expires_at  TIMESTAMPTZ NOT NULL,
  seat_count  INT NOT NULL,
  status      TEXT NOT NULL,                       -- ACTIVE | PAYING | CONFIRMED | EXPIRED | RELEASED
  idempotency_key UUID NOT NULL,
  UNIQUE (user_id, idempotency_key)                -- a key is scoped to its user
);
CREATE UNIQUE INDEX one_active_hold ON holds (user_id, event_id)
  WHERE status IN ('ACTIVE', 'PAYING');

CREATE TABLE webhook_events (provider_event_id TEXT PRIMARY KEY);  -- webhook dedup

CREATE TABLE orders (
  order_id     UUID PRIMARY KEY,
  hold_id      UUID UNIQUE NOT NULL,               -- one order per hold, ever
  user_id      BIGINT NOT NULL,
  amount_cents INT NOT NULL,
  payment_ref  TEXT,                               -- provider's PaymentIntent id, no card data
  status       TEXT NOT NULL                       -- PENDING | PAID | REFUND_PENDING | REFUNDED | CANCELLED
);
```

Event metadata and search live in a separate store (Postgres + Elasticsearch/OpenSearch). They are
read-heavy, cacheable and never on the contention path.

---

## 4. High-level design

```text
                        ┌───────────────────────── CDN / edge ─────────────────────────┐
 Client ───────────────▶│ static pages, seat map snapshots, waiting-room page + queue  │
                        └───────┬───────────────────────────────┬──────────────────────┘
                                │ admitted (signed token)       │ browse/search
                                ▼                               ▼
                         ┌────────────┐                   ┌────────────┐
                         │ Booking API│                   │ Event API  │──▶ Search index
                         └─────┬──────┘                   └────────────┘
                 hold/confirm  │                    seat map snapshots + SSE diffs
                               ▼                               ▲
                   ┌──────────────────────┐  CDC   ┌───────────┴────────┐
                   │ Postgres (seats,     │───────▶│ Seat map builder   │
                   │ holds, orders)       │        │ (per hot event)    │
                   └──────────┬───────────┘        └────────────────────┘
                              │ outbox
                              ▼
                   ┌──────────────────────┐        ┌────────────────────┐
                   │ Kafka: order events  │───────▶│ Ticket issuance,   │
                   └──────────────────────┘        │ email, analytics   │
                                                   └────────────────────┘
          Payment provider ◀── checkout ── Booking API ◀── signed webhook ── Payment provider
          Expiry sweeper (every few seconds) releases holds whose expires_at < now()
```

---

## 5. Deep dives

### 5.1 Making a hold atomic

**Choice:** one conditional `UPDATE` in Postgres, all-or-nothing across the requested seats.
`$seat_ids` is deduplicated first, so its `cardinality()` is the real seat count.

```sql
BEGIN;
UPDATE holds SET status = 'EXPIRED'                          -- the user's own lapsed holds (§7)
 WHERE user_id = $user_id AND event_id = $event_id
   AND status = 'ACTIVE' AND expires_at < now();
INSERT INTO holds (hold_id, event_id, user_id, seat_count, expires_at, status, idempotency_key)
VALUES (...) ON CONFLICT (user_id, idempotency_key) DO NOTHING
RETURNING hold_id;
-- no row: this key already made a hold (its response was lost). COMMIT and return that hold.
SELECT seat_id FROM seats                                   -- lock in a fixed order
 WHERE event_id = $event_id AND seat_id = ANY($seat_ids)
 ORDER BY seat_id FOR UPDATE;
UPDATE seats
   SET status = 'HELD', hold_id = $hold_id, hold_expires_at = now() + interval '10 minutes'
 WHERE event_id = $event_id
   AND seat_id = ANY($seat_ids)
   AND (status = 'AVAILABLE'
        OR (status = 'HELD' AND hold_expires_at < now()))   -- lazily reclaim expired holds
RETURNING seat_id;
-- if the number of rows returned < cardinality($seat_ids): ROLLBACK and return 409 with the taken seats
COMMIT;
```

Why this works: each row update takes a row lock, and the `WHERE` re-checks the status after the
lock is acquired under Read Committed. Two concurrent holds on the same seat serialize; the second
sees `status = 'HELD'` and updates zero rows. Sorting `$seat_ids` alone does not fix lock order (a
scan locks rows in physical order), so the `SELECT ... ORDER BY seat_id FOR UPDATE` takes the locks
in a fixed order first, which avoids deadlocks between two multi-seat holds. Checkout, the webhook
and the sweeper change one hold's seats; after locking that hold's row (the webhook and the
sweeper's hard timeout: its order row), they lock its seats with the same `ORDER BY seat_id FOR
UPDATE` before updating them, or they could deadlock with a hold request for those seats. The
idempotent `INSERT` first means a client retry after a lost response gets its own hold back
instead of a 409 for seats it already holds.

The `OR ... hold_expires_at < now()` clause is **lazy expiry**: correctness does not depend on the
sweeper running on time for `HELD` seats; there the sweeper only makes the seat map look right.
`PAYING` seats do depend on it (§5.3).

Alternatives and why not:

| Option | Problem |
|---|---|
| Read, check in app, then write | Race between check and write; two users both "see" the seat free |
| Distributed lock per seat (Redis) | Extra system on the correctness path; a lease can expire mid-operation; still need the DB write |
| Redis `SET seat NX EX 600` as the hold | Very fast, but now the source of truth for holds is a cache. A failover can lose holds and resell seats. Fine as a **pre-filter** in front of Postgres for extreme events, not as the record. |
| `SERIALIZABLE` transactions | Correct, but retries under heavy contention waste work; the conditional update gives the same safety with no retries |

**Flips when:** general admission with no seat map. Then use a counter row with
`UPDATE inventory SET remaining = remaining - $n WHERE event_id = $e AND remaining >= $n`, and if
that single row becomes the bottleneck, split it into N sub-counters (buckets) and pick one at random.

### 5.2 Surviving the on-sale: virtual waiting room

33K arrivals per second, all wanting the same seat map and the same best seats, would melt the
booking path even though only a few thousand holds per second are useful.

1. **Queue at the edge.** Before the on-sale, all traffic for the event goes to a static waiting
   page served by the CDN. People arriving before the start time get a **random** position
   (arrival order before 10:00 is meaningless and rewards bots); people arriving after get FIFO.
2. **Admit at a controlled rate.** An admission service releases N users per second, where N is
   set from what the booking path can sustain (for example 2K/s), and lowered automatically when
   hold latency or error rate rises. This is admission control, not rate limiting per user.
3. **Signed admission token.** Admitted users get a short-lived token (signed, bound to user id
   and event id, valid for a hold plus its payment window so nobody is sent back mid-purchase).
   The Booking API checks the signature locally, so verifying it costs no database call.
4. **Tell people the truth.** Show position and an estimate. When no seat is available, pause
   admission (holds may still lapse and return seats); once every seat is `SOLD`, tell the rest of
   the queue it is sold out instead of letting them in to fail.

This turns a thundering herd into a steady stream the system was sized for.

### 5.3 Payment and booking consistency

Payments are slow and can fail in odd ways (timeout after charging). The flow is a small saga:

1. `checkout`: in one transaction, move the hold to `PAYING` only if it is still live, and create
   the `PENDING` order:
   ```sql
   SELECT status, event_id FROM holds WHERE hold_id = $h AND user_id = $u FOR UPDATE;  -- $e
   -- PAYING: a retry. COMMIT and return the same PaymentIntent. Not ACTIVE: ROLLBACK, 409.
   SELECT seat_id FROM seats WHERE event_id = $e AND hold_id = $h ORDER BY seat_id FOR UPDATE;
   UPDATE seats SET status = 'PAYING'
    WHERE event_id = $e AND hold_id = $h AND status = 'HELD' AND hold_expires_at > now();
   -- rows < holds.seat_count: ROLLBACK, 409 (hold expired or reclaimed)
   UPDATE holds SET status = 'PAYING' WHERE hold_id = $h;   -- lapsed-hold cleanup skips it now
   INSERT INTO orders (order_id, hold_id, user_id, amount_cents, status)
   VALUES (..., 'PENDING');
   ```
   Then create the provider's PaymentIntent with **idempotency key = hold_id** (hold and event
   ids in its metadata, for the webhook) and save its id in `orders.payment_ref`, so a retried
   checkout gets the same PaymentIntent back and never creates a second charge. The sweeper
   skips `PAYING` holds until a hard timeout, say 15 minutes. At the hard timeout it **cancels the
   PaymentIntent first** (if `payment_ref` was never saved, a create with the same key returns
   it) and releases the seats only if the cancel succeeds or it was already cancelled; if the
   payment is still processing, it waits for the next sweep; if the provider says the payment
   already succeeded, it confirms the order with the webhook's transaction below.
2. Provider calls our webhook (verify the signature). In one transaction:
   ```sql
   INSERT INTO webhook_events VALUES ($provider_event_id) ON CONFLICT DO NOTHING;
   -- 0 rows: duplicate event. Return 200.
   SELECT status FROM orders WHERE hold_id = $h FOR UPDATE;  -- serializes with the sweeper
   -- PAID (the sweeper or reconciliation got there first): no-op, COMMIT, return 200.
   SELECT seat_id FROM seats WHERE event_id = $e AND hold_id = $h ORDER BY seat_id FOR UPDATE;
   UPDATE seats SET status = 'SOLD' WHERE event_id = $e AND hold_id = $h AND status = 'PAYING';
   -- rows = holds.seat_count:
   UPDATE holds SET status = 'CONFIRMED' WHERE hold_id = $h;
   UPDATE orders SET status = 'PAID' WHERE hold_id = $h;
   INSERT INTO outbox (event) VALUES ('order_paid', ...);
   -- otherwise (seats were released): ROLLBACK, then in a new transaction:
   INSERT INTO webhook_events VALUES ($provider_event_id)   -- again: ROLLBACK removed it
     ON CONFLICT DO NOTHING;
   UPDATE orders SET status = 'REFUND_PENDING'
    WHERE hold_id = $h AND status IN ('PENDING', 'CANCELLED');
   -- 1 row: INSERT INTO outbox (event) VALUES ('order_refund', ...). No PAID, no order_paid.
   ```
3. The outbox relay publishes `order_paid`; ticket issuance and email consume it idempotently.
4. A **reconciliation job** compares provider charges with orders every few minutes. For a
   succeeded charge whose order is not `PAID`, it runs the webhook's transaction: confirm if the
   seats are still `PAYING`, else refund. Never rely on the webhook alone.

Say the edge case explicitly: the hard timeout cancels the payment before it frees the seats, so a
slow payer is either confirmed or cleanly cancelled. A refund is the fallback only when the seats
were released anyway, and the user is told why. Choosing the hard timeout is a product trade-off
between fairness to the queue and pain for slow payers.

### 5.4 Keeping the seat map fresh

- The seat map builder consumes change data capture (CDC) from the `seats` table and keeps an
  in-memory map per hot event. Every second it writes a compressed snapshot with a version number
  to the CDN/object store and publishes the diff.
- Clients load the snapshot, then subscribe to an SSE stream of diffs. SSE is enough because
  updates only flow server → client, and it works through proxies with plain HTTP.
- The map is allowed to be a second or two stale. The **hold** is the authority: if a user picks
  a seat that was just taken, the 409 tells them and the client refreshes.
- For a 10M-user on-sale, push only section-level counts to the waiting crowd and the full map
  only to admitted users.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Postgres primary fails mid on-sale | Synchronous replica promoted; in-flight holds that did not commit are retried by clients with the same idempotency key. Admission rate drops automatically while latency is high. |
| Expiry sweeper stops | `HELD` seats are fine: lazy expiry in the hold query still reclaims them, and the seat map shows stale holds until it recovers. `PAYING` seats are not: only the sweeper's hard timeout frees them, so they stay stuck. Alert on sweeper lag. |
| Payment provider slow | Holds stay `PAYING`; admission slows because fewer seats free up; users see "processing" instead of a failure. |
| Webhook lost | Reconciliation job finds the paid charge and confirms or refunds. |
| Deploy during an on-sale | Freeze deploys for the hot event's services; the booking path is stateless, so a rolling deploy is safe but not worth the risk. |
| Hot partition | A mega-event gets its own database through the shard map (`event_id → database`); a hash partition cannot hold one event alone. Keying everything by event id makes this a placement decision, not a redesign. |

---

## 7. Security and abuse

- **Bots:** waiting room with randomized pre-start order, pre-registration with verified accounts
  for the biggest events, device and behavior scoring, CAPTCHA only for suspicious sessions.
- **Limits:** max 8 seats per hold; one active hold per account per event, enforced by the partial
  unique index `one_active_hold` (a conflict returns 409; the hold transaction first marks the
  user's own lapsed `ACTIVE` holds `EXPIRED`, so they do not block); per-address limits at
  checkout, and per-card limits through the provider's risk rules on its card fingerprint, since
  we never see the card.
- **Admission tokens:** short-lived, bound to user and event, so they cannot be shared or resold.
- **Payments:** card data never touches our servers; the provider's hosted fields keep us out of
  most PCI scope. We store only the provider reference.
- **Privacy:** buyer names on tickets are visible only to the buyer and the venue's entry system.

---

## 8. Evolution

| Phase | What to build | Signal to move on |
|---|---|---|
| MVP | One Postgres, conditional `UPDATE` holds, cron sweeper, provider-hosted checkout | First event that sells out in minutes |
| Growth | Cached seat map snapshots + SSE diffs, outbox, reconciliation, search index | Seat map reads dominate database CPU |
| Scale | Virtual waiting room with adaptive admission, a shard map that gives mega-events their own database, bot scoring, a Redis pre-filter for the top events | On-sales with more than ~100× more buyers than seats |

What not to build yet: a distributed lock service, multi-region active-active booking (one region
per event is fine; events are local), or a custom payment processor.

---

## 9. What changes by level

- **Mid:** gets the conditional update or a lock right, explains hold expiry, draws a clean API.
- **Senior:** names the crux early (small write path, huge arrival path), designs the waiting room
  and the payment saga, handles the late-payment edge case.
- **Staff:** sizes admission from the booking path's capacity, argues why Redis must not be the
  source of truth for holds, plans reconciliation and deploy freezes, and addresses fairness and
  bots as product decisions with trade-offs.

---

## 10. Trade-offs at a glance

| Decision | Chosen | Given up | Flips when |
|---|---|---|---|
| Hold mechanism | Conditional `UPDATE` in Postgres | Some throughput vs an in-memory store | One event needs more than ~10K holds/s |
| Expiry | Lazy in the query + sweeper | Map can show stale holds briefly | Never; this is strictly safer |
| Overload | Waiting room with admission tokens | Users wait | Inventory is large relative to demand |
| Seat map | Snapshot + SSE diffs, 1-2 s stale | Exactness on screen | Never needed; the hold is the authority |
| Payment | Provider-hosted, idempotency key = hold id, reconciliation | Some UX control | Regulatory need to own payments |
