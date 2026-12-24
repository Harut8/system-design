# Metrics and Logging Platform: Design Document

An interview-length design for the [metrics and logging task](../tasks/metrics-monitoring.md).
For depth on every component, the [SRE and observability track](../sre-observability/ROADMAP.md)
has full chapters; this page is the 45-minute version.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Samples | 6.7M/s | Write-optimized, append-only storage; no row-per-sample database. |
| Bytes per sample | ~1.3 bytes after delta-of-delta timestamps and XOR value compression (Gorilla-style) | 6.7M × 86,400 × 1.3 B ≈ **750 GB/day** of metrics, ~11 TB for 15 days. Small enough to keep recent data in memory and on SSD, older in object storage. |
| Active series | 100M | The label index and in-memory head block are sized by series count, not by samples. Cardinality is the real scaling limit. |
| Head memory | 100M series × 3 replicas × ~4-8 KB ≈ **1.2-2.4 TB** of ingester RAM | 1.2-2.4 TB at ~15 GB per ingester → **~80-160 ingesters**; series count, not samples, sizes the fleet. |
| Logs | 10 TB/day ≈ 116 MB/s | ~10× compression → ~1 TB/day, ~30 TB for 30 days in object storage. A full-text index is roughly 2× raw or more with replicas on SSD (≈600 TB for 30 days). How you index decides the bill. |

---

## 2. Ingest

- **Pull vs push.** Prometheus-style pull (scrape `/metrics` every 15 s) gives a built-in "is the
  target up?" signal and lets the server control load. Push (OpenTelemetry/OTLP, remote write)
  suits short-lived jobs and crossing network boundaries. Run a full Prometheus (not agent mode,
  which cannot evaluate rules) in each cluster: it scrapes locally, evaluates that cluster's critical
  alert rules, and **remote-writes** to the central store: pull at the edge, push to the center.
  Run it as an identical **pair** so one crash does not stop the cluster's paging; the distributors'
  HA tracker keeps samples from one replica per cluster, and alerts drop the replica label so
  Alertmanager sees one alert, not two.
- **Distributors** receive writes, validate them, enforce per-tenant limits (samples/s, series
  count, label length), and shard by **series id** (hash of the metric name and labels) to
  **ingesters**, replicating each series to 3 ingesters in different zones (a write succeeds on 2 of 3).
- Ingesters keep recent data (~2 hours) in an in-memory **head block** with a write-ahead log,
  then cut immutable compressed blocks and upload them to object storage. They keep serving the
  last ~13 h after upload, overlapping the store gateways, so a block the gateways have not loaded
  yet is not a gap in queries or rule results; the compactor deletes merged source blocks only after
  a delay for the same reason.

---

## 3. Storage

```text
 head (memory + WAL, last ~2 h) ──▶ 2 h blocks (chunks + label index) ──▶ object storage
                                     compactor merges into larger blocks (Thanos: 8 h, 2 d, 14 d), dedups
                                     replicas, writes 5 m blocks from ≥ 2 d blocks and 1 h from 14 d blocks
```

- **Chunks:** per series, ~120 samples compressed together.
- **Label index:** an inverted index from `label=value` to series ids (posting lists). A query
  intersects posting lists to find series, then reads their chunks for the time range.
- **Downsampling:** Thanos writes 5 m blocks for data older than 40 h and 1 h blocks after 10 days,
  but only from blocks spanning at least 40 h and 10 days, so compaction must reach those sizes
  (with 24 h maximum blocks nothing is ever downsampled).
  Each window stores count, sum, min, max and a counter aggregate, so `rate()`, `avg` and `max` stay
  correct. Mimir and Cortex do not downsample; they rely on query splitting and caching instead.
- **Retention:** delete whole blocks past retention; keep downsampled blocks longer.

Logs use a different store: see 5.4.

---

## 4. High-level design

```text
 Per-cluster Prometheus (scrape, local rules) ──remote write / OTLP──────────────▶ ┌──────────────┐
                                                                                   │ Distributors │ limits
                                                                                   └──────┬───────┘
                                                      shard by series, replicate ×3       ▼
                                                                                   ┌──────────────┐
                                                                                   │ Ingesters    │ head + WAL
                                                                                   └──────┬───────┘
                                                                                          ▼ blocks
                                         Compactor ◀──────────── Object storage (blocks) ◀┘
                                                                         ▲
 Grafana / API ─▶ Query frontend (split by time, cache, limits) ─▶ Queriers ─▶ ingesters (recent) + store gateways (old)

 Alerting: per-cluster Prometheus evaluates critical rules locally ─▶ Alertmanager (dedup, group, silence, route) ─▶ paging
           central ruler (cross-cluster rules only, separate pool) ─▶ same Alertmanager
 Meta-monitoring: an independent small Prometheus outside the platform + dead man's switch
 Logs: log agent per host (scrub secrets) ─▶ log distributors ─▶ chunk store (labels index + compressed chunks in object storage)
```

---

## 5. Deep dives

### 5.1 Cardinality

Every unique combination of label values is a new series. A label like `user_id`, `request_id`
or a raw URL path turns one metric into millions of series, each with index entries and memory in
the head block. Symptoms: ingesters run out of memory, queries slow down, cost explodes.

Controls:
- Per-tenant limits on active series and on series per metric, enforced at the distributor (reject
  with a clear error).
- A per-scrape `sample_limit` in the per-cluster Prometheus: a target that explodes fails its scrape
  (`up == 0`, which alerts) instead of running out of memory in the Prometheus that evaluates that
  cluster's critical rules. Distributor limits alone come too late for that.
- Drop or rewrite high-cardinality labels in the per-cluster Prometheus (relabeling); normalize paths
  (`/users/123` → `/users/:id`).
- Cardinality dashboards per team, so owners see what they cost.
- Watch **churn**, not just active series: `pod` and `container_id` labels create new series on
  every deploy and autoscale, so the series stored over 15 days far exceed the 100M active. Limit
  churn per tenant and drop per-instance labels where the service-level aggregate is enough.
- High-cardinality data belongs in logs or traces, not metrics.

### 5.2 Queries

- The **query frontend** splits long ranges into day-sized pieces, runs them in parallel, caches
  results for completed days, and enforces per-tenant limits on series touched and bytes read.
- Recent data comes from ingesters (memory); older data from blocks via store gateways that cache
  indexes and hot chunks.
- Ranges longer than a few days automatically use **downsampled** blocks (Thanos); on Mimir, the
  same job falls to query splitting, the results cache and recording rules.

### 5.3 Alerting that survives

- Critical rules run **in each cluster's own Prometheus** and send straight to Alertmanager, so
  they keep firing when the central ingesters or queriers are down. The central ruler (its own
  pool, separate from ad hoc queries) handles only cross-cluster rules.
- **Missing data:** when ingest stops, `rate()` returns nothing and alerts resolve silently. Pair
  each critical rule with an `absent()` or `up == 0` alert, and evaluate central rules with a small
  delay (for example 1 minute) so late remote-write samples are not missed. That delay puts central
  rules outside the 2-minute target, one more reason paging rules run locally.
- **Latency budget for the 2-minute target:** scrape 15 s + remote-write lag + evaluation 60 s +
  `group_wait` 30 s (the default) ≈ 105 s, so `for: 1m` misses it. Paging rules use 30 s
  evaluation, `for:` ≤ 30 s and `group_wait` 10 s (local evaluation also removes the remote-write lag).
- Alertmanager runs as a small cluster (gossip for dedup) across zones, outside the central
  store's failure domain, and routes, groups and silences alerts.
  Every rule evaluator sends to **all** Alertmanager replicas, not through a load balancer; gossip
  dedups.
- **Who watches the watcher:** an independent monitor outside the platform checks the platform
  itself, and every rule evaluator (each cluster's Prometheus pair and the central ruler) sends a
  "dead man's switch" alert that always fires to an external service; if one stops arriving, that
  evaluator or the alerting path is broken.

### 5.4 Logs

| Approach | How | Good | Cost |
|---|---|---|---|
| Full-text index (Elasticsearch/OpenSearch) | Index every token | Fast arbitrary text search | Index is often as large as the data; expensive at 10 TB/day |
| **Label index + compressed chunks** (Loki-style) | Index only labels (service, pod, level); store logs compressed in object storage; grep chunks at query time | Cheap storage and ingest | Text search scans data; fast only when labels narrow it down |
| Columnar store (ClickHouse-style) | Structured logs as columns | Fast aggregations on fields | Needs structured logging discipline |

**Choice:** label index + chunks for general logs, with structured (JSON) logs encouraged; a
full-text index only for the subset that needs it (security, audit). Sampling and per-service
quotas at the agent keep volume in check.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Ingester dies | Two other replicas hold the series; the WAL replays on restart |
| Object storage slow | Recent queries (from ingesters) still work; long-range queries degrade |
| Ingest overload | Distributors shed by tenant according to limits; per-cluster Prometheus buffers (WAL) and retries remote write. After a long outage, buffered samples older than the head (~1 h) are rejected unless an out-of-order window is configured |
| Query of death | Frontend limits and timeouts; queries cannot starve rule evaluation |
| Whole platform down | Per-cluster Prometheus keeps evaluating critical rules and paging; external meta-monitoring pages the platform team |

---

## 7. Security, privacy and cost

- Scrub secrets and personal data in agents before data leaves the host (regex and structured
  field rules); logs with personal data have short retention and restricted access.
- Tenancy by team: separate limits, query isolation, and per-team cost reports
  (series × retention, log bytes) so teams own their spend.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Prometheus per cluster, Alertmanager, Grafana, Loki | Need a global view and longer retention |
| Growth | Remote write to a scalable store on object storage, query frontend, per-team limits | Cardinality and cost incidents |
| Scale | Multi-tenant sharded ingest, downsampling, cost reporting, meta-monitoring | |

---

## 9. What changes by level

- **Mid:** time-series storage basics, push vs pull, dashboards and alerts.
- **Senior:** compression arithmetic, head block + WAL + blocks, label index, cardinality limits,
  separate alert evaluation.
- **Staff:** cost model per team, log indexing trade-off, meta-monitoring, multi-tenant isolation.
