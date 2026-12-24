# Webhook Delivery Platform: Design Document

An interview-length design for the [webhook delivery task](../tasks/webhook-delivery.md). The
pattern is **reliable delivery to endpoints you do not control**: commit the event with the data,
retry patiently, isolate every endpoint, and treat customer URLs as hostile input.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Events | 1B/day ≈ 11.5K/s, peak ~30K/s | Fan-out to endpoints (most events go to one or two) gives a similar number of HTTP requests. |
| Endpoint behavior | Most respond in < 1 s; a long tail is slow or down | Concurrency per endpoint must be capped; slow endpoints hold connections. |
| Retries | Up to 3 days with backoff (≈17 attempts, see 5.2) | Failed deliveries live in a delay queue or scheduler, not in memory. |
| Endpoints | 1M | Per-endpoint state (queue depth, failure streak, concurrency) must be cheap. |
| In flight | Little's law: 30K/s × ~1 s, plus the slow tail held up to the 10 s timeout ≈ 30-50K requests | Async I/O workers; connection pools per destination host. |
| Storage | ~1B delivery rows + ~1.1B attempt rows a day at ~100-150 B ≈ 200-300 GB/day, ~6-9 TB for 30 days (payloads extra, in blob storage) | A sharded SQL or wide-column store keyed by endpoint_id, with TTL-based expiry. |

---

## 2. API

```text
POST /webhook_endpoints        {url, events: ["payment.succeeded", ...]} → {id, secret}
POST /webhook_endpoints/{id}/rotate_secret   {expire_old_in: "24h" | "0"} → new secret
                                             (0 = revoke at once, for a leaked secret)
GET  /webhook_endpoints/{id}/deliveries?status=failed&cursor=
POST /events/{event_id}/redeliver            {endpoint_id}   (must belong to the event's account;
                                                              within the 30-day event retention)

Delivered request:
POST <customer url>
  Webhook-Id: evt_123                 (stable across retries, for dedup)
  Webhook-Timestamp: 1766550000       (time of this attempt, not of the event)
  Webhook-Signature: v1,<base64 HMAC-SHA256(secret, id.timestamp.body)>   (space-separated list during rotation)
  body: {"id": "evt_123", "type": "payment.succeeded", "created": ..., "data": {...}}
```

This follows the Standard Webhooks format. Every attempt (retry or manual replay) gets a fresh
timestamp and is signed again; otherwise retries would fail the customer's freshness check.
Customers verify the signature over the **raw** body with a constant-time compare, reject
timestamps older than a few minutes (replay protection), and deduplicate by `Webhook-Id`.

---

## 3. Data model

```text
endpoints    (endpoint_id PK, account_id, url, event_types, secrets[] (each with expires_at), status: active | disabled, failure_since)
events       (event_id PK, account_id, type, payload_ref, created_at)        retained 30 days
deliveries   (event_id, endpoint_id) PK → worker_shard, status, attempts, next_attempt_at, last_status_code, last_error
               index (worker_shard, next_attempt_at)     pickup of due rows; worker_shard = hash(endpoint_id) mod N
               index (endpoint_id, next_attempt_at)      per-endpoint caps, backlog and the customer UI
attempt_log  (event_id, endpoint_id, attempt_no) → ts, status_code, latency, response_snippet   for the customer UI
```

---

## 4. High-level design

```text
 Product service: BEGIN; update business row; INSERT outbox(event); COMMIT
        │
        ▼ outbox relay (CDC or poller)
 Kafka: events ──▶ Fan-out: match endpoints by account + type ──▶ deliveries rows (DB-backed queue)
                                                                     │
                       ┌─────────────────────────────────────────────┘
                       ▼
          Delivery workers (sharded by endpoint_id; never wait on an endpoint)
            - per-endpoint and per-destination-host concurrency limits, token bucket
            - POST via egress proxy (SSRF-safe), timeout 10 s
            - 2xx → done; else schedule retry (backoff + jitter)
                       │ failures
                       ▼
          Delay queue indexed by (worker_shard, next_attempt_at) ──▶ each worker polls its shards for due rows
          Endpoint health: failure streak → auto-disable after 3 days → email customer
```

---

## 5. Deep dives

### 5.1 Never lose an event

The event is written to an **outbox table in the same transaction** as the business change (the
payment row). A relay reads the outbox (change data capture or polling) and publishes to Kafka,
then marks rows sent. If anything crashes, the event is still in the outbox. A crash between
publish and mark republishes the event, so `event_id` is assigned in the outbox row (never by the
relay) and fan-out inserts `deliveries` rows insert-if-absent on `(event_id, endpoint_id)`; a
replayed event or fan-out batch then creates no second delivery. Delivery itself is
at-least-once, so the `Webhook-Id` lets customers deduplicate.

### 5.2 Retries and isolation

- **Backoff schedule:** for example 5 s, 30 s, 2 min, 10 min, 1 h, then every 6 h until 3 days
  (≈17 attempts in all), each with jitter. Retries live in a durable delay queue (rows indexed by
  (worker_shard, next_attempt_at) in a database, or a scheduler), so a worker restart loses nothing.
- **Per-endpoint isolation:** 1M real queues would be too many, and Kafka partitions keyed by
  endpoint would let a slow endpoint block its partition neighbours. Instead, "per-endpoint
  queues" are rows in the DB-backed delay queue. Workers own shards and pick up due rows through
  the (worker_shard, next_attempt_at) index, never by probing 1M endpoints; the (endpoint_id,
  next_attempt_at) index serves per-endpoint caps and the customer UI. A worker claims a due row
  by moving its `next_attempt_at` forward by a lease (for example 60 s, well above the 10 s
  timeout) in the same update; if the worker dies, the row simply comes due again. Each endpoint has a concurrency cap (for example 10 in-flight requests) and a rate limit, plus a cap
  per destination host (many endpoints can share one server). An endpoint lives on one shard, so
  its cap is local to one worker; endpoints on one host span shards, so the host cap is a shared
  counter (for example in Redis). A worker never waits on an endpoint:
  at its cap or with its breaker open, the delivery is parked back in the delay queue. Short
  timeouts (10 s) and async I/O keep slow endpoints cheap; chronically slow endpoints are routed
  to a separate slow-lane worker pool.
- **Circuit breaking per endpoint:** after a streak of failures, attempts slow down to probe
  occasionally rather than hammering a dead server.
- **Auto-disable** after 3 days of failure, notify the customer, keep events for replay.
- **Endpoint changed mid-retry:** each attempt reads the endpoint's current URL, secrets and
  status rather than a copy in the delivery row. A deleted or disabled endpoint cancels its pending
  deliveries instead of sending them.

### 5.3 Signatures and SSRF

- HMAC-SHA256 over `id.timestamp.body` with a per-endpoint secret, re-signed on every attempt;
  the attempt timestamp lets customers reject replays. Secret rotation keeps the old secret valid
  for a window and sends both signatures (`v1,<a> v1,<b>`) during it. Secrets are encrypted at rest.
- **SSRF:** a customer URL is untrusted. Validate the scheme (https) and port (443, or a short
  allow-list). Resolve DNS **at send time** and allow only globally routable unicast addresses
  (an `is_global` check), rather than keeping a deny-list. That rejects, for example, 0.0.0.0/8,
  private (10/8, 172.16/12, 192.168/16), 100.64.0.0/10, loopback, link-local (169.254/16,
  metadata), 198.18.0.0/15, multicast and broadcast, and IPv6 `::`, `::1`, `fc00::/7`,
  `fe80::/10` and multicast. Unwrap addresses that embed IPv4 (IPv4-mapped `::ffff:a.b.c.d`, NAT64
  `64:ff9b::/96`, 6to4 `2002::/16`) and check the inner address too, or refuse them. Parse decimal
  and octal IP forms before checking. Then **connect to the validated IP** (Host and SNI = the hostname) so a second
  lookup cannot rebind to an internal address; the egress proxy enforces the check itself. Do not
  follow redirects: Standard Webhooks counts a 3xx as a failure, and a redirect would bypass the check.
- Send from a dedicated egress proxy fleet in an isolated network with no route to internal
  services. The proxy hosts can still reach their own 169.254.169.254, so block it with a host
  firewall and require IMDSv2.

### 5.4 Ordering

Retries make strict ordering expensive: one failed event would block every later event to that
endpoint. Most platforms deliver **unordered** and include `created` timestamps and object
versions; customers who need the latest state fetch it from the API on receipt ("thin" events).
Offer per-endpoint FIFO only as an opt-in, with the throughput penalty explained.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Delivery worker crash | Leased deliveries return to their queues; at-least-once redelivery |
| Kafka outage | Events wait in the product outbox; relay catches up |
| Mass customer outage (a cloud region down) | Thousands of endpoints fail at once; per-endpoint backoff keeps load bounded; retries spread by jitter when they recover |
| Our egress IPs blocked by a customer firewall | Publish egress IP ranges; keep them stable |

---

## 7. Customer-facing operations

- Delivery logs with status codes and latency per attempt, searchable by event id.
- Manual replay of one event or a time range.
- Test events from the dashboard; CLI for local development.
- Payload choice: full objects are convenient but spread personal data to every endpoint; thin
  events (ids only) make customers fetch with their API key, which keeps access control in one place.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Outbox, jobs table, worker pool with retries, signatures | One customer's outage slows everyone |
| Growth | Per-endpoint queues and limits, SSRF-safe egress, delivery logs, replay, secret rotation | Volume and noisy endpoints |
| Scale | Workers sharded by endpoint, adaptive backoff and auto-disable, regional egress, thin events | |

---

## 9. What changes by level

- **Mid:** queue + workers + retries with backoff, signatures.
- **Senior:** outbox, per-endpoint isolation, idempotency via event ids, SSRF.
- **Staff:** ordering trade-off as an API contract, thin vs fat payloads and privacy, auto-disable
  policy, operating egress at scale.
