## System Design Task: Ticket Booking (Ticketmaster)

### Problem Statement

Design a ticket booking system for concerts and sports events. Users browse events, see a seat
map, pick seats, hold them while they pay, and receive tickets. Popular on-sales are the hard
part: a stadium tour can put millions of people in front of 50,000 seats at 10:00 sharp.

The core question is **contention**: many buyers want the same small set of rows, and the system
must never sell one seat twice while still feeling fast to the person who gets it.

---

### Functional Requirements

1. **Browse and search** events by name, artist, venue, city and date.
2. **View an event** with a live seat map (available, held, sold) or general-admission counts.
3. **Hold seats**: a user selects up to 8 seats and they are reserved for them for 10 minutes.
4. **Book**: the user pays within the hold window and receives tickets.
5. **Release**: holds that are not paid in time return to the pool automatically.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Correctness | A seat is never sold twice. No double charges. |
| Peak on-sale traffic | 10M users arriving within 5 minutes for one event of 50K seats |
| Normal traffic | 100M page views/day across ~100K active events |
| Seat map read latency | p99 under 200 ms |
| Hold latency | p99 under 500 ms during an on-sale |
| Availability | Browsing 99.99%; booking may degrade to a queue but must not lose paid orders |
| Fairness | Users who arrived earlier should mostly get earlier access; bots should not win |

### Out of Scope

Resale marketplace, dynamic pricing, venue management tools, refunds beyond a cancel API.

---

### What You Should Deliver

1. Requirements and the two or three numbers that drive the design.
2. API for browse, seat map, hold and book.
3. Data model for events, seats, holds and bookings.
4. High-level architecture for normal traffic.
5. Deep dives:
   - How a hold is made atomically and expires on time
   - How the system survives a 10M-user on-sale (virtual waiting room, admission control)
   - How payment and booking stay consistent if the payment provider is slow or fails
   - How the seat map stays fresh without hammering the database
6. Failure handling, bot defense, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/ticketmaster-design.md) · [Transactions and concurrency](../databases/05-transactions-and-concurrency.md) · [Locks and fencing](../distributed-systems/03-consensus-raft-and-distributed-locking.md) · [Sagas, outbox, idempotency](../distributed-systems/06-distributed-transactions-sagas-outbox-idempotency.md) · [Load control](../distributed-systems/34-adaptive-load-control-and-backpressure.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. Two users click the same seat in the same millisecond. Walk through exactly what each sees. *(One conditional update wins; the other gets a clear "just taken" and a refreshed map.)*
2. The Redis instance holding seat holds restarts. *(The database is the source of truth for holds; Redis is only a cache, or holds live in Postgres with an expiry column.)*
3. Payment succeeds at minute 10:01, after the hold expired and the seat was re-held by someone else. *(Check the hold token at confirm time; refund, or keep a grace period before re-releasing.)*
4. Bots take 40% of seats in the first minute. *(Waiting room with randomized admission, verified fan pre-registration, per-account and per-card limits.)*
5. General admission: 20,000 identical tickets, no seat map. What changes? *(A counter with a conditional decrement, or pre-minted ticket rows, instead of per-seat rows.)*

**Must answer (security, privacy, operations):**

- How you stop one account or card from holding hundreds of seats
- What happens to holds and payments during a deploy in the middle of an on-sale
- Who can see buyer names and payment data; PCI scope stays with the payment provider

**Phase it (MVP → Growth → Scale):** MVP: Postgres with a conditional `UPDATE` per seat and a hold expiry column, cron to release. Growth: cached seat maps, SSE updates, idempotent payment flow. Scale: virtual waiting room in front of hot events, per-event partitioning, bot scoring.

Score yourself with the [rubric](README.md#scoring-rubric).
