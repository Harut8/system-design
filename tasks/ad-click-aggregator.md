## System Design Task: Ad Click Aggregator

### Problem Statement

Design the system that records clicks on ads and lets advertisers see click counts per ad, per
minute, hour and day, in near real time. The same counts feed billing, so they must be accurate,
not just roughly right.

The question tests **counting at scale on a stream**: event time vs processing time, late and
duplicate events, hot keys, exactly-once results, and reconciling the fast numbers with a slow,
exact batch recount.

---

### Functional Requirements

1. When a user clicks an ad, record the click and redirect the user to the advertiser's page.
2. Advertisers query clicks for their ads over any time range, at minute granularity for the last
   7 days and hourly/daily for 2 years, with filters such as country and device.
3. Counts are visible within about a minute of the click.
4. Duplicate and fraudulent clicks are excluded from billed counts.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Clicks | 10B/day, ~1M/s at peak |
| Ads | 10M active ads; a few viral ads get a large share of clicks |
| Redirect latency | p99 under 50 ms added |
| Freshness | Aggregates available within 1 minute |
| Accuracy | Billing numbers match an exact recount; no click counted twice, none lost |
| Query latency | Advertiser dashboard queries p99 under 1 s |

### Out of Scope

Ad serving and auctions, impression tracking (same pattern, larger volume), fraud model internals.

---

### What You Should Deliver

1. Requirements, the numbers that matter, and the API.
2. The click path from user to stored event.
3. The streaming aggregation: windows, watermarks, late events, dedup, exactly-once output.
4. Storage and query design for advertisers.
5. Deep dives:
   - Hot ads and partition skew
   - Reconciliation with a batch recount, and which number is billed
   - Recovering from a bad deploy that miscounted for an hour
6. Failure handling, abuse, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/ad-click-aggregator-design.md) · [Stream processing, watermarks, exactly-once](../distributed-systems/22-stream-processing-flink-watermarks-eos.md) · [Kafka](../distributed-systems/07-kafka-and-event-streaming.md) · [Batch processing](../distributed-systems/23-batch-processing-spark-mapreduce.md) · [OLAP databases](../databases/08-olap-databases.md) · [Distributed counter](distributed-counter.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. Mobile clients send clicks up to 30 minutes late after being offline. *(Event-time windows with allowed lateness; late updates rewrite the window's row; very late events go to the batch path.)*
2. One Super Bowl ad gets 20% of all clicks. *(Salt the key into N sub-keys, pre-aggregate, then combine.)*
3. The stream job crashes and replays the last 10 minutes from Kafka. *(Checkpointed state plus idempotent upserts keyed by ad and window, so replays overwrite rather than add.)*
4. Finance asks why the dashboard said 1,002,310 and the invoice says 1,001,977. *(Fast path vs reconciled batch path; billing uses the reconciled number; the difference is late fraud decisions and duplicates or very late clicks the stream missed.)*
5. A bug double-counted clicks for 2 hours yesterday. *(Raw events are immutable in object storage; recompute those windows and overwrite.)*

**Must answer (security, privacy, operations):**

- How a click is deduplicated, and why the client cannot be trusted to say "this is a new click"
- What user data the click event holds, and how long you keep it
- How you would detect click fraud fast enough to stop billing for it

**Phase it (MVP → Growth → Scale):** MVP: write clicks to a log table, hourly batch rollups, advertisers query the rollup table. Growth: Kafka + stream processor with minute windows, OLAP store for queries, raw events archived. Scale: key salting for hot ads, exactly-once sinks, daily reconciliation that corrects the fast numbers, fraud scoring in the stream.

Score yourself with the [rubric](README.md#scoring-rubric).
