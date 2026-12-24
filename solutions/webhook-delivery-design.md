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
| Retries | Up to 3 days with backoff (~15-20 attempts) | Failed deliveries live in a delay queue or scheduler, not in memory. |
| Endpoints | 1M | Per-endpoint state (queue depth, failure streak, concurrency) must be cheap. |

---

## 2. API

```text
POST /webhook_endpoints        {url, events: ["payment.succeeded", ...]} → {id, secret}
POST /webhook_endpoints/{id}/rotate_secret   → new secret; old one valid for 24 h
GET  /webhook_endpoints/{id}/deliveries?status=failed&cursor=
POST /events/{event_id}/redeliver            {endpoint_id}

Delivered request:
POST <customer url>
  Webhook-Id: evt_123                 (stable across retries, for dedup)
  Webhook-Timestamp: 1766550000
  Webhook-Signature: v1=<HMAC-SHA256(secret, id.timestamp.body)>
  body: {"id": "evt_123", "type": "payment.succeeded", "created": ..., "data": {...}}
```

Customers verify the signature, reject timestamps older than a few minutes (replay protection),
and deduplicate by `Webhook-Id`.

---

## 3. Data model

```text
endpoints    (endpoint_id PK, account_id, url, event_types, secrets[], status: active | disabled, failure_since)
events       (event_id PK, account_id, type, payload_ref, created_at)        retained 30 days
deliveries   (event_id, endpoint_id) PK → status, attempts, next_attempt_at, last_status_code, last_error
attempt_log  (event_id, endpoint_id, attempt_no) → ts, status_code, latency, response_snippet   for the customer UI
```

---

## 4. High-level design

```text
 Product service: BEGIN; update business row; INSERT outbox(event); COMMIT
        │
        ▼ outbox relay (CDC or poller)
 Kafka: events ──▶ Fan-out: match endpoints by account + type ──▶ deliveries rows + per-endpoint queues
                                                                     │
                       ┌─────────────────────────────────────────────┘
                       ▼
          Delivery workers (sharded by endpoint_id)
            - per-endpoint concurrency limit and token bucket
            - POST via egress proxy (SSRF-safe), timeout 10 s
            - 2xx → done; else schedule retry (backoff + jitter)
                       │ failures
                       ▼
          Retry scheduler (time-bucketed delay queue) ──▶ back into endpoint queues when due
          Endpoint health: failure streak → auto-disable after 3 days → email customer
```

---

## 5. Deep dives

### 5.1 Never lose an event

The event is written to an **outbox table in the same transaction** as the business change (the
payment row). A relay reads the outbox (change data capture or polling) and publishes to Kafka,
then marks rows sent. If anything crashes, the event is still in the outbox. Delivery itself is
at-least-once, so the `Webhook-Id` lets customers deduplicate.

### 5.2 Retries and isolation

- **Backoff schedule:** for example 5 s, 30 s, 2 min, 10 min, 1 h, then every few hours until
  3 days, each with jitter. Retries live in a durable delay queue (time buckets in a database or a
  scheduler), so a worker restart loses nothing.
- **Per-endpoint isolation:** deliveries are partitioned by endpoint. Each endpoint has a
  concurrency cap (for example 10 in-flight requests) and a rate limit. A slow endpoint fills its
  own queue and nobody else's. Short timeouts (10 s) stop slow endpoints from holding worker
  connections; workers use async I/O so thousands of in-flight requests are cheap.
- **Circuit breaking per endpoint:** after a streak of failures, attempts slow down to probe
  occasionally rather than hammering a dead server.
- **Auto-disable** after 3 days of failure, notify the customer, keep events for replay.

### 5.3 Signatures and SSRF

- HMAC-SHA256 over `id.timestamp.body` with a per-endpoint secret; include the timestamp so
  customers can reject replays. Secret rotation keeps the old secret valid for a window and signs
  with both during it.
- **SSRF:** a customer URL is untrusted. Validate the scheme (https), resolve DNS **at send time**,
  and refuse private, loopback, link-local and cloud metadata addresses (and re-check after
  redirects, or do not follow redirects). Send from a dedicated egress proxy fleet in an isolated
  network with no route to internal services.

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
