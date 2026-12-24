# Notification System: Design Document

An interview-length design for the [notification system task](../tasks/notification-system.md).
The pattern is **fan-out through unreliable third parties**, with priorities so the urgent never
waits behind the bulk.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Volume | 1B/day ≈ 11.5K/s average | Queues and stateless workers; easy at average. |
| Broadcast | 100M users in 30 min ≈ **55K/s** on top of normal traffic | Bulk sending dominates peak load; provider rate limits become the real ceiling. |
| Transactional latency | < 2 s to the provider | Its own queue and workers, never shared with bulk. |
| Providers | APNs, FCM, 1-2 email providers, 2 SMS providers | External rate limits, outages, and per-message cost (SMS is expensive). |

---

## 2. API

```text
POST /notifications
  {
    "idempotency_key": "order-123-shipped",
    "category": "order_updates",              // maps to preferences and priority
    "priority": "transactional | normal | bulk",
    "recipients": {"user_ids": [...]} | {"segment_id": "de_active_users"},
    "template_id": "order_shipped_v3",
    "data": {"order_id": "123", "eta": "2026-12-27"},
    "channels": ["push", "email"],            // optional; default from category
    "send_at": "2026-12-26T09:00:00", "timezone_mode": "recipient_local"   // optional
  }
  → 202 {notification_id}
GET /notifications/{id}         status and per-channel counts
```

Each calling team has an API key with a quota and an allowed list of categories and segments.

---

## 3. Data model

```text
preferences      (user_id, category, channel) → enabled; quiet_hours; timezone; locale
consents         (user_id, channel, source, ts)                 proof of opt-in (email/SMS)
devices          (user_id, device_id) → push_token, platform, last_seen, valid
templates        (template_id, version, locale) → title, body, allowed variables
notifications    (notification_id PK, idempotency_key UNIQUE, team, category, priority, status, counts)
deliveries       (notification_id, user_id, channel) PK → status, provider, provider_msg_id, attempts, ts
inbox            (user_id, created_at, notification_id) → read/unread       in-app channel
```

`deliveries` is high volume; keep it in a wide-column store with a TTL (for example 90 days) and
roll up stats to `notifications`.

---

## 4. High-level design

```text
 Teams ─▶ ┌──────────────┐  validate, quota, dedup   ┌───────────────────────────────────┐
          │ Notification │──────────────────────────▶│ Kafka topics by priority          │
          │ API          │                           │ transactional | normal | bulk     │
          └──────┬───────┘                           └───────┬─────────────────┬─────────┘
                 │ segment / scheduled                        │                 │
                 ▼                                            ▼                 ▼
          ┌──────────────┐ expand segment in batches   ┌─────────────────────────────────┐
          │ Scheduler +  │────────────────────────────▶│ Router workers                  │
          │ fan-out      │  (per time zone at send_at) │ prefs + quiet hours + caps      │
          └──────────────┘                             │ → render template → per-channel │
                                                       └──┬────────┬────────┬────────┬───┘
                                                          ▼        ▼        ▼        ▼
                                                       push q   email q   sms q   inbox write
                                                          │        │        │
                                                   provider adapters with rate limiters,
                                                   circuit breakers, failover ──▶ APNs/FCM, email, SMS
                                                          │
                                         provider callbacks (delivered, bounced, invalid token) ──▶ deliveries, devices
```

---

## 5. Deep dives

### 5.1 Priorities and isolation

- Separate topics **and separate worker pools** per priority. A worker pool for transactional
  traffic is never busy with bulk.
- Provider rate limits are split: reserve part of each provider's limit for transactional sends.
  Bulk uses what is left and backs off first.
- Bulk sends are paced by a token bucket per provider; if a blast would exceed the 30-minute
  target, it slows down rather than starving other traffic.

### 5.2 Providers: limits, retries, failover

- Each channel adapter holds a **rate limiter** matching the provider's published limits and a
  **circuit breaker**. On repeated errors it opens, and critical messages fail over to the second
  provider (SMS, email). Push has one provider per platform, so it can only retry.
- Retries with exponential backoff and full jitter for retriable errors (timeouts, 429, 5xx);
  give up after a deadline that depends on the category (a 2FA code older than 5 minutes is useless).
- Permanent errors update state: APNs/FCM "unregistered token" → mark the device invalid; email
  hard bounce → suppress the address; SMS opt-out reply → disable SMS for that user.

### 5.3 Segments and time-zone scheduling

- A segment is a query over user data. The fan-out service resolves it in batches (for example
  10K user ids per message) from a precomputed segment table, and enqueues batches, so one blast
  is many small jobs that can be paced and resumed.
- For "9 am local time", the scheduler splits recipients by time zone and creates one scheduled
  job per zone, fired by the [job scheduler](../solutions/job-scheduler-postgres-deep-dive.md).
- Preferences and unsubscribes are checked **at send time** by the router, so a user who
  unsubscribes during a blast is not messaged.

### 5.4 Dedup and frequency caps

- The API stores `idempotency_key` with a unique constraint, so a caller retry cannot create a
  second notification.
- Workers record `(notification_id, user_id, channel)` before calling the provider; a redelivered
  queue message finds the row and skips. Provider calls themselves are at-least-once, so very
  rare duplicates remain possible; say so.
- **Frequency caps** per user and category (for example at most 3 marketing pushes a day) kept in
  Redis counters with daily expiry; transactional categories are exempt.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Provider outage | Breaker opens; critical traffic fails over; bulk pauses and resumes later |
| Worker crash | Kafka redelivers; dedup on deliveries prevents double sends in practice |
| Kafka lag on bulk | Bulk is late; transactional unaffected by design |
| Template error (missing variable) | Render fails validation at send time; the notification is rejected for that template version, not sent with blanks |
| Runaway caller | Per-team quotas and a manual kill switch per notification and per team |

---

## 7. Compliance and abuse

- Store proof of consent for email and SMS; every marketing message includes unsubscribe, and
  unsubscribes take effect immediately.
- Teams can only send categories and segments they are approved for. Sending to a segment over a
  size threshold needs a second approval and a preview, which prevents the accidental "notify
  everyone".
- Templates limit which personal fields they can include; no sensitive data in push text shown on
  lock screens.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | API, one queue, a worker per channel, provider SDKs, simple preferences | Marketing traffic delays transactional messages |
| Growth | Priority topics and pools, templates, retries, delivery tracking, invalid-token cleanup | Provider outages, large segments |
| Scale | Segment fan-out with pacing, time-zone scheduling, multi-provider failover, frequency caps, team quotas | |

---

## 9. What changes by level

- **Mid:** queue + workers per channel, preferences, retries.
- **Senior:** priority isolation, idempotency, provider limits and breakers, send-time preference
  checks.
- **Staff:** provider capacity reservation, segment pacing, compliance and approvals, frequency
  caps as a product policy, cost per channel.
