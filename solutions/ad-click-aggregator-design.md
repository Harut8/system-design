# Ad Click Aggregator: Design Document

An interview-length design for the [ad click aggregator task](../tasks/ad-click-aggregator.md).
The pattern is **counting at scale on a stream**, with the twist that the numbers are billed, so
"approximately right" is not good enough.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Clicks | 10B/day ≈ 115K/s average, ~1M/s peak | A durable log (Kafka) absorbs the stream; no database takes 1M inserts/s per row cheaply. |
| Event size | ~300 bytes | ~3 TB/day raw. Cheap in object storage; keep it all as the source of truth. |
| Keys | 10M ads × a few dimensions | Rows per minute = distinct (ad, country, device) combos that got a click, so never more than clicks: ~7M/min on average (115K/s × 60), up to ~60M at peak, usually far fewer since clicks repeat combos. |
| Freshness | 1 minute | Stream processing with 1-minute tumbling windows that fire early every ~10 s. |
| Accuracy | Billed numbers must be exact | A second, batch path recounts from raw events and is the billing source. |

The two paths to name up front: a **fast path** (stream, ~1 minute, very close to exact) and a
**correct path** (batch over immutable raw events, hours, exact). This is the classic lambda
shape; the stream can also be re-run over the raw log (kappa) to fix mistakes.

---

## 2. API

```text
Click path (public):
  GET /c/{click_token}        → 302 to advertiser URL; logs the click
      click_token = signed {impression_id, ad_id, campaign_id, advertiser_id, ts, dest_url_hash}

Advertiser query path (authenticated):
  GET /ads/{ad_id}/clicks?from=&to=&granularity=minute|hour|day&group_by=country,device
  GET /campaigns/{id}/clicks?...
```

The click token is created and signed when the ad is served. It carries an `impression_id`
that makes each click identifiable, so we can deduplicate without trusting the browser.

---

## 3. High-level design

```text
 Browser ─click─▶ ┌──────────────┐  302  ──▶ advertiser site
                  │ Click        │
                  │ redirect svc │──produce (acks=all)──▶ ┌───────────────────────────────┐
                  └──────────────┘                         │ Kafka: clicks (partition by   │
                                                           │ ad_id, salted for hot ads)    │
                                                           └──────┬──────────────┬─────────┘
                                                                  │              │
                                       fast path (Flink)          ▼              ▼  archive (raw, immutable)
                              ┌─────────────────────────────────────┐   ┌────────────────────────┐
                              │ dedup by impression_id → fraud score │   │ Object storage (Parquet│
                              │ → 1-min event-time windows per ad    │   │ partitioned by hour)   │
                              └──────────────┬──────────────────────┘   └──────────┬─────────────┘
                                             │ upsert (ad, minute, dims)           │ daily/hourly
                                             ▼                                     ▼ batch recount (Spark)
                              ┌─────────────────────────────────────┐   ┌────────────────────────┐
                              │ OLAP store (ClickHouse/Druid/Pinot) │◀──│ Reconciled aggregates  │
                              │ minute → hour → day rollups         │   │ overwrite fast numbers │
                              └──────────────┬──────────────────────┘   └────────────────────────┘
                                             ▼
                                  Advertiser query API ── billing reads reconciled tables only
```

---

## 4. Deep dives

### 4.1 The click path

- The redirect service verifies the token signature, writes the event to Kafka with `acks=all`,
  and returns the 302. If Kafka is slow, it still redirects (the user must not wait) and buffers
  the event on a persistent volume, fsynced (group commit every few ms) before the 302, and
  replayed on restart, so a dead node does not take clicks with it. Losing a click costs money;
  delaying it does not. LB/CDN access logs are kept as an independent source for reconciliation.
- Tokens older than a max age (from `ts` in the token) still redirect but are not counted, so
  a replayed old token cannot count again after its dedup state expired. The age check uses
  `server_ts`, so the stream and the batch apply the same cut.
- The event: `impression_id, ad_id, campaign_id, advertiser_id (denormalized from the token),
  click_ts (event time), server_ts, country, device, ip_hash, user_agent_hash`. Raw IP and full
  user agent are only kept as long as fraud checks need. `click_ts` is the server's receive time;
  an offline mobile client's own time is clamped to [token `ts`, `server_ts`], so a wrong or
  hostile clock cannot push the watermark into the future and make everyone's clicks late.

### 4.2 Windows, watermarks and late events

- Aggregate by **event time** (`click_ts`), not by when the event reached us; otherwise a Kafka lag
  spike moves clicks into the wrong minute.
- **Watermark** = "we believe all events up to time T have arrived". With most events arriving
  within seconds, a watermark of max event time minus 30 s closes a minute window about 30 s after
  it ends. That alone is up to ~90 s after a click, so the window also **fires early every ~10 s**
  with its running count; with a cache TTL of ≤10 s, a click shows within ~30 s.
- **Allowed lateness** of, say, 30 minutes: a late event re-opens its window in state and emits an
  updated count for that `(ad, minute)`. Events later than that go to a side output and are
  picked up by the batch path.

### 4.3 Exactly-once results

Three pieces together:

1. **Dedup** by `impression_id` in keyed state with a TTL (a click on the same impression within
   the TTL counts once). Flink state TTL runs on processing time, so set it to the token max age
   plus the longest lag or buffered replay we tolerate; otherwise a duplicate that sat in a buffer
   arrives after the first copy's state expired and counts twice. Bloom filters can cut memory
   but give false positives, which here means dropping real clicks, so use exact keyed state
   (RocksDB-backed) and size it.
2. **Checkpointed state** in the stream processor, aligned with Kafka offsets, so after a crash it
   resumes from a consistent point.
3. **Idempotent sink**: the output row key is `(ad_id, window_start, dims)` and the write is an
   upsert of the full count, not an increment. A replay rewrites the same value. "Upsert" differs
   by store: ClickHouse `ReplacingMergeTree` with a version column collapses rows only at merge
   time, so queries need `FINAL` or `argMax(clicks, version)`; Pinot upserts by primary key, on
   real-time tables (offline-table upsert exists only in recent builds); Druid has no row upsert,
   so ingest deltas through its exactly-once Kafka ingestion and fix periods by overwriting whole
   time intervals. Transactional sinks (two-phase commit to Kafka) are the alternative when the
   sink cannot upsert.

### 4.4 Hot ads

Kafka partitions by `ad_id`, so one viral ad lands on one partition and one task (20% of 1M/s at
300 B is ~60 MB/s, more than one partition should take). Fix it with **key salting**: for ads above
a click-rate threshold, use key `ad_id#(1 + hash(impression_id) % N)`, as the Kafka key in the
redirect service and as the aggregation key in the stream job.
Each sub-key is counted in parallel; a second, small aggregation step sums the N partial counts per
`(ad, minute, dims)`. Late updates and early firings re-emit a sub-key's full partial, so the
combine step keeps the **latest** partial per `(ad, minute, dims, salt)` in state and re-sums; it
never adds (or store salted rows and sum at query time). Salted sub-keys are numbered 1..N and an
unsalted ad counts as salt 0 and goes through the same combine step, so an ad that switches into
salting mid-window just adds partials and never collides with one of them. Dedup runs in its own
stage keyed by `impression_id`, before salting, so the switch cannot split one impression's dedup
state.

### 4.5 Storage and queries

- An OLAP column store holds `(advertiser_id, campaign_id, ad_id, minute, country, device) →
  clicks`, sorted by `(advertiser_id, ad_id, time)` so one advertiser's queries scan contiguous
  data.
- Roll minute data up to hourly and daily tables; keep minutes for 7 days, hours and days for 2
  years. Queries pick the coarsest table that covers the range. Do not build rollups with
  insert-triggered views (e.g. a materialized view into `SummingMergeTree`): each re-emitted full
  minute count would be added again. Rebuild hour/day rows from the final minute rows once
  allowed lateness has passed (the open hour reads minute rows), or feed additive rollups deltas
  only, never full counts.
- Cache popular dashboard queries for at most ~10 s, matching the early-firing interval.

### 4.6 Reconciliation and what gets billed

- Raw Parquet is partitioned by arrival hour. Hour H is reconciled once arrival partition H+1 is
  closed and fully archived (about 2 h after H starts, which covers the 30-minute allowed
  lateness), reading arrival partitions H and H+1 and keeping `click_ts` in H; dedup
  also checks impression ids seen in earlier hours within the dedup TTL. The batch applies the
  same dedup and the latest fraud decisions and writes **reconciled** counts; a daily run redoes
  the day with late fraud decisions and the very late side output.
- Reconciled counts go to their own tables, which the fast path never writes, so a late stream
  emit cannot overwrite them. Reads use reconciled rows for every hour already reconciled (a small
  table records the last reconciled hour) and fast rows only after it, so a fast row whose clicks
  were all removed as duplicates or fraud does not show through. Billing uses only reconciled
  counts. Dashboards show a "final" badge only after the daily run.
- Alert when fast and reconciled numbers differ by more than a small threshold: it is the best
  early signal of a bug in the stream job.
- Fixing a bad deploy: raw events are immutable, so re-run the batch job (or replay the stream job
  over the archived log, starting one dedup TTL early so dedup state is warm) for the affected
  hours and overwrite their rows.

---

## 5. Failure handling

| Failure | What happens |
|---|---|
| Kafka unavailable | Redirect service buffers to a persistent volume (fsynced) and keeps redirecting; replays when Kafka returns or the node restarts; LB logs catch anything still lost |
| Stream job crash | Restores from the last checkpoint, replays from Kafka offsets; idempotent upserts absorb duplicates |
| Stream job falls behind | Freshness alert; dashboards show "data delayed until hh:mm"; autoscale task slots; correctness unaffected |
| OLAP node loss | Replicated segments; queries served from replicas |
| Bad aggregation logic shipped | Detected by fast-vs-reconciled drift; recompute from raw and overwrite |

---

## 6. Security, privacy and abuse

- Signed click tokens stop forged clicks on arbitrary ads and open redirects to arbitrary URLs.
- Fraud: per-IP-hash and per-device click rates, data-center IP ranges, click-to-conversion
  ratios, and an ML score in the stream; fraudulent clicks are excluded from billing in the
  reconciled path even if the decision comes later.
- Advertisers can only query their own ads (authorization on `advertiser_id` at the query API).
- Privacy: hash IPs and user agents with a rotating salt, drop them after the fraud window, keep
  only aggregates long-term. Raw events with personal data have a short retention.

---

## 7. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Clicks into a partitioned Postgres table, hourly rollups, dashboards on rollups | Write rate or freshness complaints |
| Growth | Kafka, stream job with minute windows, OLAP store, raw archive in object storage | Billing disputes, hot ads |
| Scale | Exactly-once sinks, key salting, hourly + daily reconciliation, fraud scoring in the stream | |

What not to build yet: a custom stream processor or a custom OLAP engine.

---

## 8. What changes by level

- **Mid:** queue + workers that count, a time-series or OLAP store, a redirect that logs.
- **Senior:** event time and watermarks, dedup by impression id, idempotent upserts, rollups,
  hot keys.
- **Staff:** fast vs reconciled paths and which one bills, recompute from immutable raw data,
  drift alerts, fraud decisions arriving late, privacy retention.

---

## 9. Trade-offs at a glance

| Decision | Chosen | Given up | Flips when |
|---|---|---|---|
| Time | Event time with watermarks | Simplicity of processing time | Never for billing |
| Dedup | Exact keyed state | Memory (vs Bloom filter) | Counts are not billed |
| Output | Upsert full counts | Raw throughput of increments | Sink cannot upsert (use transactional writes) |
| Correctness | Batch reconciliation supersedes the stream | Two pipelines to run | Stream alone is provably exact and fraud decisions are instant |
| Hot keys | Salting above a threshold | Extra combine step | No skewed ads |
