## System Design Task: Webhook Delivery Platform

### Problem Statement

Design the webhook system of an API platform like Stripe or GitHub: when something happens in a
customer's account (payment succeeded, issue opened), the platform sends an HTTP POST to URLs the
customer registered. Customers' servers are slow, down, misconfigured or hostile, and the platform
must still deliver every event reliably without letting one bad endpoint hurt everyone else.

The question tests **reliable delivery to endpoints you do not control**: outbox, retries over
days, per-endpoint isolation, signing, ordering trade-offs, and SSRF safety.

---

### Functional Requirements

1. Customers register endpoints (URL + event types) and get a signing secret.
2. Every matching event is POSTed to each endpoint with a signature.
3. Failed deliveries are retried with backoff for up to 3 days.
4. Customers see delivery logs and can replay events.
5. Endpoints that fail for days are disabled and the customer is notified.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Events | 1B/day, ~30K/s peak |
| Endpoints | 1M registered |
| Latency | First attempt within 5 s of the event, p99 |
| Reliability | At-least-once; no event lost once committed |
| Isolation | A slow or failing endpoint never delays delivery to other customers |
| Safety | Customer URLs can never be used to reach internal services |

### Out of Scope

Event generation inside each product, customer-side SDKs (mention signature verification).

---

### What You Should Deliver

1. Requirements, numbers, API.
2. Data model for endpoints, events and delivery attempts.
3. High-level design.
4. Deep dives:
   - Never losing an event between the product database and the webhook system
   - Retries, backoff and per-endpoint isolation
   - Signatures, replay protection, and SSRF prevention
   - Ordering: why most platforms do not guarantee it, and what customers should do
5. Failure handling, observability for customers, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/webhook-delivery-design.md) · [Sagas, outbox, idempotency](../distributed-systems/06-distributed-transactions-sagas-outbox-idempotency.md) · [Resilience patterns](../distributed-systems/33-resilience-patterns-circuit-breakers.md) · [Notification system](notification-system.md) · [Job scheduler](job-scheduler.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. A big customer's endpoint starts taking 30 s per request. *(Short timeouts, per-endpoint concurrency limits and queues, so their backlog does not block others.)*
2. The service crashes after committing a payment but before sending the event. *(Transactional outbox in the product database.)*
3. A customer registers `http://169.254.169.254/latest/meta-data`. *(Resolve DNS, block private and metadata ranges, send from isolated egress proxies.)*
4. A customer complains events arrive out of order. *(Include timestamps and object versions; customers fetch the latest state; per-endpoint FIFO only as an opt-in at lower throughput.)*
5. An endpoint has been down for 3 days with 2M events queued. *(Disable, notify, keep events for replay; do not retry forever.)*

**Must answer (security, privacy, operations):**

- How customers verify signatures and rotate secrets without downtime
- What payload data is sent (thin events vs full objects) and the privacy trade-off

**Phase it (MVP → Growth → Scale):** MVP: outbox table, a worker pool that POSTs with retries in a jobs table. Growth: per-endpoint queues and concurrency limits, signing with rotation, delivery logs and replay, SSRF-safe egress. Scale: sharded delivery workers by endpoint, adaptive backoff and auto-disable, regional egress, thin events.

Score yourself with the [rubric](README.md#scoring-rubric).
