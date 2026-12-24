# Top-K Trending: Design Document

An interview-length design for the [top-K task](../tasks/top-k.md). The pattern is **counting and
ranking a stream** and knowing when approximate is good enough.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Views | 10B/day ≈ 115K/s, peak ~300K/s | Stream processing over Kafka; counts aggregated in memory. |
| Items | 1B | Exact counters for every item in every window and country is the memory problem: 1B × 8 bytes = 8 GB per (window, country) if dense, though most items get no views in a short window. |
| Active items per hour | Maybe 100M with at least one view | The 1-hour window is tractable exactly; 30-day and per-country windows push toward approximation or aggregation from coarser buckets. |
| Reads | Very high (home pages) | Lists are precomputed and served from cache; reads never touch the counting path. |

---

## 2. API

```text
GET /top?window=1h|24h|30d|all&country=DE&category=music&k=100
  → {generated_at, items: [{item_id, count}...]}
```

---

## 3. High-level design

```text
 Views ─▶ Kafka (partition by item_id) ─▶ ┌───────────────────────────────────┐
                                          │ Stream job, per partition:        │
                                          │  pre-aggregate (combine per batch)│
                                          │  per-item counts in minute buckets│
                                          │  every minute: local top-K' (K'>K)│
                                          └──────────────────┬────────────────┘
                                                             ▼
                                          ┌───────────────────────────────────┐
                                          │ Merger: combine local top-K'      │
                                          │ → global top-K per window/country │
                                          └──────────────────┬────────────────┘
                                                             ▼
                                         Results store (key: window|country|category) ─▶ cache/CDN ─▶ API
 All-time and 30-day: daily batch over raw views in object storage, merged with today's stream counts
```

---

## 4. Deep dives

### 4.1 Exact counting by partition

Partition the stream **by item id**. Each item's full count lives in exactly one task, so local
counts are complete for the items a partition owns. Each task keeps a heap of its top K' items
per window and country and emits it every minute. The merger takes the union and sorts.

Because each item is counted in one place, the merged top-K is **exact** as long as each
partition sends at least K items. (If instead the stream were partitioned randomly, each partition
would hold partial counts for every item, and merging local top-K lists could miss an item that is
#101 everywhere but #50 overall. That is why partition by item, or send K' > K and accept small
errors.)

**Hot items:** one viral video on one partition. Pre-aggregate in the producer or the first
operator (count locally for a second, emit `(item, n)`), so the hot partition receives a few
messages per second for that item instead of thousands.

### 4.2 Sliding windows

Keep counts in **minute buckets** per item. The 1-hour count is the sum of the last 60 buckets.
Each minute: add the newest bucket, subtract the bucket that left the window. The 24-hour window
uses hour buckets built from minute buckets. Memory stays proportional to active items times
bucket count, and old buckets are dropped.

### 4.3 Approximate counting for big dimensions

For 30-day windows across 200 countries and many categories, exact per-item counters get large.
Two standard tools:

- **Count-Min Sketch**: a d × w array of counters with d hash functions. Increment one counter per
  row; estimate = minimum across rows. It never undercounts and overcounts by a bounded amount
  with high probability. Pair it with a min-heap of the current top K: after incrementing, if the
  item's estimate beats the heap's minimum, insert it.
- **Space-Saving (heavy hitters)**: keep exactly M counters; when a new item arrives and all are
  used, replace the smallest and inherit its count. It finds the frequent items with guaranteed
  error bounds using fixed memory.

Use approximation to find **candidates**, then compute exact counts for those candidates from
the batch path if exact numbers are displayed.

### 4.4 Serving

The merger writes each list as one small object (K items) keyed by window, country and category.
API servers and a CDN cache them for 30-60 s. A list request is one cache read.

---

## 5. Failure handling

| Failure | What happens |
|---|---|
| Stream task restarts | Restores bucket state from its checkpoint and replays from Kafka offsets; lists may pause a minute |
| Merger slow | Last good lists keep being served with their `generated_at` |
| Late views | Event-time buckets with a short allowed lateness; very late views are counted by the batch path |
| Bot spike on one item | Upstream fraud filter; plus a rule that sudden jumps from new or low-trust sources are held before entering lists |

---

## 6. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Hourly SQL over a views table, results table | Freshness and table size |
| Growth | Stream job partitioned by item, minute buckets, per-minute top-K, cached results | Memory for long windows and many dimensions |
| Scale | Sketches for candidates, batch exact counts for long windows, hot-key pre-aggregation, trending score | |

---

## 7. What changes by level

- **Mid:** counts + a heap, precomputed results, caching.
- **Senior:** partition by item for exactness, minute buckets for sliding windows, hot-key
  pre-aggregation.
- **Staff:** when approximation is acceptable and how to bound its error, Count-Min vs
  Space-Saving, the merge correctness argument, fast vs batch paths.
