## System Design Task: Notification System

### Problem Statement

Design a notification platform that other teams in a company use to reach users by mobile push,
email, SMS and in-app inbox. A team sends "notify user 42 that their order shipped" or "tell all
users in Germany about the sale", and the platform handles preferences, templates, delivery
through external providers, retries and tracking.

The question tests **fan-out through unreliable third parties**: priority queues, provider rate
limits and failover, user preferences and quiet hours, deduplication, and not spamming people.

---

### Functional Requirements

1. Send a notification to one user, a list, or a segment (up to 100M users).
2. Channels: mobile push (APNs, FCM), email, SMS, in-app inbox.
3. Respect user preferences per category and channel, unsubscribes and quiet hours.
4. Templates with localization and personalization.
5. Schedule notifications for later, including "at 9 am in each user's time zone".
6. Track sent, delivered, opened, failed.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Volume | 1B notifications/day; broadcasts of 100M users finished within 30 minutes |
| Latency | Transactional (password reset, 2FA) delivered to the provider in under 2 s p99 |
| Reliability | At-least-once to the provider; a user does not get the same notification twice in practice |
| Priority | A marketing blast never delays a 2FA code |
| Compliance | Unsubscribe honored immediately; consent records kept |

### Out of Scope

The content decisions of each team, campaign UI, ML send-time optimization (mention it).

---

### What You Should Deliver

1. Requirements, numbers, API.
2. Data model: preferences, device tokens, notification records.
3. High-level design.
4. Deep dives:
   - Priorities and isolation between transactional and bulk traffic
   - Provider integration: rate limits, retries, failover, invalid tokens
   - Segment broadcasts and time-zone scheduling
   - Deduplication and frequency caps
5. Failure handling, abuse and compliance, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/notification-system-design.md) · [Kafka](../distributed-systems/07-kafka-and-event-streaming.md) · [Resilience patterns](../distributed-systems/33-resilience-patterns-circuit-breakers.md) · [Load control](../distributed-systems/34-adaptive-load-control-and-backpressure.md) · [Job scheduler](job-scheduler.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. A 100M-user blast starts and 2FA codes slow down. *(Separate queues and workers per priority; bulk is rate-limited and preemptible.)*
2. The SMS provider starts returning errors for 20% of messages. *(Circuit breaker per provider, failover to a second provider for critical traffic.)*
3. A bug makes the order service send "your order shipped" five times. *(Idempotency key per logical notification; dedup window.)*
4. Send the sale at 9 am local time for every user. *(Bucket users by time zone; schedule one job per zone.)*
5. A user unsubscribes while a blast is mid-flight. *(Check preferences at send time, not only at enqueue.)*

**Must answer (security, privacy, operations):**

- Consent and unsubscribe rules (email and SMS laws), and how you prove consent
- Which teams may send to which segments, and how you stop an accidental "notify everyone"
- What personal data templates may include

**Phase it (MVP → Growth → Scale):** MVP: one API, a queue, workers per channel, provider SDKs. Growth: priority queues, preference service, templates, retries with backoff, delivery tracking. Scale: segment fan-out with time-zone scheduling, multi-provider failover, frequency caps, per-team quotas.

Score yourself with the [rubric](README.md#scoring-rubric).
