# Notification System: Design Document

An interview-length design for the [notification system task](../tasks/notification-system.md).
The pattern is **fan-out through unreliable third parties**, with priorities so the urgent never
waits behind the bulk.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Volume | 1B/day ≈ 11.5K/s average | Queues and stateless workers; easy at average. |
| Broadcast | 100M users in 30 min ≈ **55K/s** on top of normal traffic | Bulk sending dominates peak load; provider rate limits become the real ceiling. FCM's default quota is 600K messages/minute per project (~10K/s), well below a blast's Android share (~27K/s if half the users are on Android). |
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
The API validates `data` against the template's variables before returning 202, so a missing
variable fails the call instead of failing later in the workers.

---

## 3. Data model

```text
preferences      (user_id, category, channel) → enabled; quiet_hours; timezone; locale
consents         (user_id, channel, source, ts)                 proof of opt-in (email/SMS)
devices          (user_id, device_id) → push_token, platform, last_seen, valid
                                                 push_token unique: registering it for a new user
                                                 (shared device) or logging out removes the old row
templates        (template_id, version, locale) → title, body, allowed variables
notifications    (notification_id PK, UNIQUE (team, idempotency_key), category, priority, status, counts)
outbox           (id, notification_id, payload)        written in the same transaction; relayed to Kafka
deliveries       (notification_id, user_id, channel) PK → status (sending|sent|failed), lease_until,
                                                         provider, provider_msg_id, attempts, ts
inbox            (user_id, created_at, notification_id) → read/unread       in-app channel
broadcasts       (broadcast_id, tz) → segment_id, visible_from, expires_at   one row per blast and
                                                         time zone; merged into the inbox at read time
broadcast_read   (user_id, broadcast_id) → read_at                 read state for broadcasts only
```

`deliveries` is high volume; keep it in a wide-column store with a TTL (for example 90 days) and
roll up stats to `notifications`.

---

## 4. High-level design

```text
 Teams ─▶ ┌──────────────┐ validate, quota, template ┌────────────────┐ relay ┌────────────────────────────┐
          │ Notification │── one transaction → 202 ─▶│ notifications  │──────▶│ Kafka topics by priority   │
          │ API          │                           │ + outbox       │       │ transactional|normal|bulk  │
          └──────┬───────┘                           └────────────────┘       └─────────────┬──────────────┘
                 │ segment / scheduled                                                      ▼
                 ▼                                                          ┌────────────────────────────────┐
          ┌──────────────┐ expand segment in batches                        │ Router pools, one per priority │
          │ Scheduler +  │─────────────────────────────────────────────────▶│ prefs + quiet hours + caps     │
          │ fan-out      │  (per IANA time zone at send_at)                 │ → render → queue               │
          └──────────────┘                                                  └───────────────┬────────────────┘
                                                                                            ▼
                               queues per (channel, priority): push.tx · push.normal · push.bulk
                                                                email.tx · email.normal · email.bulk
                                                                sms.tx · sms.normal · sms.bulk · inbox write
                                                                                            │
                     provider adapters per (channel, priority): rate limiters, circuit breakers,
                     failover, retry/delay topics ──▶ APNs/FCM, email, SMS
                       ├─ send response: accepted, invalid token (APNs 410, FCM UNREGISTERED) ──▶ deliveries, devices
                       ├─ email/SMS webhooks: delivered, bounced, complaint, STOP ──▶ deliveries, suppressions
                       └─ push delivered/opened: acks from the app's client SDK ──▶ deliveries
```

---

## 5. Deep dives

### 5.1 Priorities and isolation

- Separate topics, **separate router pools** and separate per-(channel, priority) queues and
  adapter workers. A bulk push backlog never sits in front of a 2FA push, and a transactional
  pool is never busy with bulk.
- Provider rate limits are split: reserve part of each provider's limit for transactional sends.
  Bulk uses what is left and backs off first.
- Bulk sends are paced by a token bucket per provider; if a blast would exceed the 30-minute
  target, it slows down rather than starving other traffic.

### 5.2 Providers: limits, retries, failover

- Each channel adapter holds a **rate limiter** matching the provider's limits and a **circuit
  breaker**. On repeated errors it opens, and critical messages fail over to the second provider
  (SMS, email). Push has one provider per platform, so it can only retry.
- **Push quotas:** FCM allows 600K messages/minute per project by default (~10K/s); a standard
  request adds at most 25%. For blasts, request a temporary increase through Firebase support
  weeks ahead, or stretch Android delivery (50M Android users at 10K/s ≈ 83 minutes). APNs
  publishes no numeric limit; watch for its throttling errors.
- Retries with exponential backoff and full jitter for retriable errors (timeouts, 429, 5xx), via
  **retry/delay topics** (for example 1 min, 10 min), never by sleeping in the consumer, which
  blocks the partition. Give up after a deadline that depends on the category (a 2FA code older
  than 5 minutes is useless).
- **2FA failover** to the second SMS provider happens only after a timeout with no delivery
  receipt, and resends the **same code**, so a user who gets both messages still has a valid code.
  The failover updates the same `deliveries` row's provider, rather than being a redelivery that
  the `sent` row would skip.
- Permanent errors update state: APNs/FCM invalid token (returned in the send response) → mark the
  device invalid only if its `push_token` still equals the token sent (compare-and-set), so a token
  the app refreshed meanwhile survives; email hard bounce or complaint → suppress the address; SMS STOP reply → disable
  SMS for that user.
- **Tracking:** APNs and FCM send no delivery callbacks; "delivered" and "opened" for push come
  from acks in the app's client SDK. Email providers send webhooks for delivered, bounced and
  complaint; email opens (tracking pixel) are approximate, since Apple Mail Privacy Protection
  preloads images. SMS providers send delivery receipts.

### 5.3 Segments and time-zone scheduling

- A segment is a query over user data. The fan-out service resolves it in batches (for example
  10K user ids per message) from a precomputed segment table, and enqueues batches, so one blast
  is many small jobs that can be paced and resumed.
- For "9 am local time", the scheduler creates one scheduled job per **IANA time zone** (for
  example `Europe/Berlin`), not per UTC offset, so DST and :30/:45 offsets come out right; jobs are
  fired by the [job scheduler](../solutions/job-scheduler-postgres-deep-dive.md). Each job resolves
  the segment **at fire time**, so new users join and moved users land in their current zone; a
  user who moves between two zone jobs is caught by the `deliveries` key, which is per
  notification, not per job. A local time skipped by a DST jump fires at the next valid minute, and
  a repeated one fires once.
- Preferences and unsubscribes are checked **at send time** by the router, so a user who
  unsubscribes during a blast is not messaged. Bulk can wait in a channel queue for many minutes
  (or until quiet hours end), so the adapter re-checks unsubscribes, suppressions and the
  notification's kill switch from a cache right before the provider call.
- **Quiet hours:** normal and bulk messages are deferred to the end of the user's quiet window,
  and dropped if their expiry passes first; transactional messages (2FA, password reset) bypass
  quiet hours.
- **Broadcast inbox:** a blast writes one `broadcasts` row per time zone, with `visible_from` set
  to that zone's send time, instead of 100M inbox rows. The inbox read merges the user's personal
  rows with broadcasts that match their segments and time zone and have `visible_from` ≤ now, so
  Tokyo does not see a 9 am Berlin blast early. The merge also applies the user's in-app
  preference for the category, since no router ran for them. Read state for broadcasts is kept per user in
  `broadcast_read` (or as one last-read timestamp per user).

### 5.4 Dedup and frequency caps

- The API stores `idempotency_key` with a unique constraint on `(team, idempotency_key)`, so a
  caller retry cannot create a second notification. The row and an **outbox** row are written in
  one transaction and a relay publishes the outbox to Kafka, so a crash between the database write
  and the Kafka write cannot drop an accepted notification.
- Workers insert the `(notification_id, user_id, channel)` row as `sending` with a short lease
  before calling the provider, and mark it `sent` once the provider accepts. The insert is
  conditional (insert-if-absent, a lightweight transaction in a wide-column store) and the lease is
  longer than the provider call timeout, so two workers cannot both own a row. A redelivered queue
  message skips a `sent` row and resends a `sending` row whose lease has expired (the worker died
  mid-call), taking it over with a compare-and-set on `lease_until`. A `sending` row whose lease has **not** expired may belong to a worker that is still
  mid-call or one that just died, so the message goes to the retry/delay topic and is checked again
  after `lease_until`; it is never committed and dropped. Skipping on the row alone would lose a
  message when a worker crashes after the insert; the lease trades that for a very rare duplicate,
  so say so.
- **Frequency caps** per user and category (for example at most 3 marketing pushes a day) kept in
  Redis with daily expiry: one Lua script gives each `notification_id` an ordinal in the user's
  per-day hash (the next count if new, the stored one if already there), and the worker skips if
  the ordinal is over the cap. It is atomic, so concurrent workers cannot both pass a
  read-then-write check, and a replayed batch gets the same ordinal back instead of counting twice
  and dropping a message that was within the cap. Transactional categories are exempt.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Provider outage | Breaker opens; critical traffic fails over; bulk pauses and resumes later |
| Worker crash | Kafka redelivers; the `sending`/`sent` lease on deliveries resends unfinished sends and skips finished ones |
| Kafka lag on bulk | Bulk is late; transactional unaffected by design |
| Template error (missing variable) | Caught at accept time before the 202; if a render still fails at send time, that delivery fails, never sent with blanks |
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
- **SMS pumping (toll fraud):** bots trigger 2FA SMS to premium numbers. Rate-limit per phone,
  IP and account, block high-risk country prefixes, and alert on conversion (codes sent vs used).
- **Email deliverability:** Gmail and Yahoo bulk-sender rules require SPF, DKIM and DMARC,
  RFC 8058 one-click unsubscribe and a low spam-complaint rate. Subscribe to complaint feedback
  loops and suppress complainers; warm up new sending IPs gradually.
- **SMS quiet hours:** TCPA rules limit marketing texts to daytime in the recipient's local time,
  so marketing SMS always goes through quiet-hours deferral.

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
