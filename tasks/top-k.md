## System Design Task: Top-K Trending (YouTube Top K, Spotify Top Songs)

### Problem Statement

Design a service that shows the most-viewed items over a time window: the top 100 videos in the
last hour, last day and all time, or the top songs this week, per country. Views arrive as a
huge stream; the lists must be fresh within a minute or two and cheap to read.

The question tests **counting and ranking on a stream**: exact vs approximate counting, sliding
windows, partial top-K per partition merged into a global answer, and hot items.

---

### Functional Requirements

1. Return the top K (K ≤ 1,000) items by view count for windows: last 1 hour, last 24 hours,
   last 30 days, all time.
2. Filter by country (about 200) and optionally category.
3. Counts are shown alongside items.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| View events | 10B/day, ~300K/s peak |
| Items | 1B videos (or 100M songs), heavily skewed popularity |
| Freshness | Lists updated within 1-2 minutes |
| Read latency | p99 under 50 ms, very high read QPS (home pages) |
| Accuracy | Exact order not required deep in the list; the top items must be right |

### Out of Scope

Personalization, view validation (assume a fraud filter upstream), recommendations.

---

### What You Should Deliver

1. Requirements, numbers, API.
2. High-level design.
3. Deep dives:
   - Exact counting with partitioned aggregation vs approximate counting (Count-Min Sketch, Space-Saving)
   - Sliding windows (1 hour, 24 hours) without recounting everything
   - Merging per-partition top-K into a global top-K, and why that is not always exact
   - Serving: precomputed lists, caching
4. Failure handling and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/top-k-design.md) · [Ad click aggregator](ad-click-aggregator.md) · [Stream processing](../distributed-systems/22-stream-processing-flink-watermarks-eos.md) · [Distributed counter](distributed-counter.md) · [Caching](../distributed-systems/08-caching-strategies-and-patterns.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. Memory for exact counts of 1B items per country per window is too much. *(Approximate with Count-Min Sketch + a heap, or Space-Saving; exact counts only for candidates.)*
2. Each partition sends its local top 100, but the true global #50 was #101 on every partition. *(Send more than K per partition, or partition by item so each item's count is complete in one place.)*
3. "Last 24 hours" must slide every minute. *(Minute buckets; add the newest, subtract the one that fell out.)*
4. A video gets 5% of all views. *(Hot key: pre-aggregate locally before the shuffle, salt the key and sum the salted partial counts in a second stage.)*
5. Product wants trending (fastest growing), not most viewed. *(Score by growth rate versus a baseline window.)*

**Must answer (security, privacy, operations):**

- How you keep bots from manipulating the lists
- What happens to the lists when the stream job restarts

**Phase it (MVP → Growth → Scale):** MVP: hourly batch job over the views table, results in a table. Growth: stream job with per-item counts in minute buckets, top-K computed every minute, results cached. Scale: approximate counting for long windows and many dimensions, hot-key pre-aggregation, per-country lists, trending scores.

Score yourself with the [rubric](README.md#scoring-rubric).
