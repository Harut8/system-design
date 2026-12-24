# Top-K Trending: Design Document

An interview-length design for the [top-K task](../tasks/top-k.md). The pattern is **counting and
ranking a stream** and knowing when approximate is good enough.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Views | 10B/day ≈ 115K/s, peak ~300K/s | Stream processing over Kafka; counts aggregated in memory. |
| Items | 1B | Exact counters for every item in every window and country is the memory problem: 1B × 8 bytes = 8 GB per (window, country) if dense, though most items get no views in a short window. |
| Active items per hour | Maybe 100M with at least one view | The 1-hour window is tractable exactly: one hour of minute buckets is at most one (item, minute) pair per view, ~115K/s × 3,600 ≈ 420M pairs × ~20 B ≈ 8 GB across the cluster (~22 GB at peak), far less with skew. 30-day and per-country windows push toward approximation or aggregation from coarser buckets. |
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
 Views ─▶ Kafka (partition by user_id) ─▶ Stage 1: pre-aggregate (item, minute, n) per second
                                                             │ shuffle by item_id
                                                             ▼
                                          ┌───────────────────────────────────┐
                                          │ Stage 2, per item_id key range:   │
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
 All-time and 30-day: daily batch totals over raw views in object storage + stream counts since
 the batch cutoff, ranked over a candidate set (see 4.3)
```

---

## 4. Deep dives

### 4.1 Exact counting by partition

Key the counting stage **by item id**. Each item's full count lives in exactly one task, so local
counts are complete for the items a task owns. A heap cannot be kept up to date, because counts
also drop as old buckets leave the window. So every minute each task recomputes its local top K'
per window and country by scanning the window totals of its active items (about 1M per task for
the 1-hour window with 100 tasks; one pass with a K'-sized min-heap), or keeps an ordered index
updated on both increments and decrements. It emits that list; the merger takes the union and sorts.

Because each item is counted in one place, the merged top-K is **exact** as long as each
task sends at least K items. (If instead the stream were partitioned randomly, each partition
would hold partial counts for every item, and merging local top-K lists could miss an item that is
#101 everywhere but #50 overall. That is why key by item, or send K' > K and accept small
errors.)

**Hot items:** one viral video. Kafka is partitioned by user (or randomly), not by item, so a hot
item's raw views spread over all partitions. Stage 1 counts locally for a second and emits
`(item, minute, n)`, keeping the event-time minute so stage 2 buckets late views correctly; only
then is the stream keyed by item, so the stage-2 task owning the hot item gets one message per
stage-1 task per second instead of thousands. Partitioning Kafka by item would put
every raw view of the hot item on one partition before any pre-aggregation could help. If one
task still cannot keep up, salt the key (`item#0` … `item#15`), and add a second merge stage that
sums the salted partial counts per item before ranking.

### 4.2 Sliding windows

Keep counts in **minute buckets** per item. The 1-hour count is the sum of the last 60 buckets.
Keep it as a running total: add each count as it lands in a bucket inside the window (late ones
too), and each minute subtract the final value of the bucket that left. Adding a bucket only once
when its minute closes would miss its late views, then subtract them later and drift low. For 24
hours, use 23 full hour buckets plus minute buckets for the two partial edge hours (the current
one and the one leaving the window), so the list still slides every minute. That means keeping
minute buckets until their hour leaves the window; only the edge hours are read, so the rest can
sit in disk-backed state (e.g. RocksDB). If that is too costly, say plainly that the 24-hour list slides
hourly. Memory stays proportional to active items times bucket count, and old buckets are dropped.

### 4.3 Approximate counting for big dimensions

For 30-day windows across 200 countries and many categories, exact per-item counters get large.
Two standard tools:

- **Count-Min Sketch**: a d × w array of counters with d hash functions. Increment one counter per
  row; estimate = minimum across rows. It never undercounts and overcounts by a bounded amount
  with high probability. Pair it with a min-heap of the current top K: after incrementing, if the
  item is already in the heap, update its count in place; otherwise insert it if its estimate beats
  the heap's minimum. Keep one sketch per day with identical size and hash functions, so a 30-day
  sketch is the cell-by-cell sum of 30 daily ones.
- **Space-Saving (heavy hitters)**: keep exactly M counters; when a new item arrives and all are
  used, replace the smallest and inherit its count. It finds the frequent items with guaranteed
  error bounds using fixed memory.

Use approximation to find **candidates**, then compute exact counts for those candidates from
the batch path if exact numbers are displayed.

**Long windows (30 days, all time):** merging the batch top list with today's stream top list has
the same "#101 everywhere" problem. Take candidates = batch top-K' ∪ today's top-K' (K' ≫ K), look
up each candidate's exact batch total and today's count, add, and rank. "Today" means everything
after the batch cutoff: the stream keeps yesterday's day count until yesterday's batch run lands,
or each night the lists would lose a day for a few hours. An item outside both lists has at most
(batch #K' + today #K'), so the result is exact as long as the K-th candidate beats that sum;
otherwise raise K'.

### 4.4 Serving

The merger writes each list as one small object (K items) keyed by window, country and category.
API servers and a CDN cache them for at most 30 s, so cache age plus the minute bucket plus
the watermark delay stays within the 1-2 minute freshness target. A list request is one cache read.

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
| Growth | Stream job keyed by item, minute buckets, per-minute top-K, cached results | Memory for long windows and many dimensions |
| Scale | Sketches for candidates, batch exact counts for long windows, hot-key pre-aggregation, trending score | |

---

## 7. What changes by level

- **Mid:** counts + a heap, precomputed results, caching.
- **Senior:** key the counting by item for exactness, minute buckets for sliding windows, hot-key
  pre-aggregation.
- **Staff:** when approximation is acceptable and how to bound its error, Count-Min vs
  Space-Saving, the merge correctness argument, fast vs batch paths.
