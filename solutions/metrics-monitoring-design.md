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
| Logs | 10 TB/day | Logs dominate storage cost; how you index them decides the bill. |

---

## 2. Ingest

- **Pull vs push.** Prometheus-style pull (scrape `/metrics` every 15 s) gives a built-in "is the
  target up?" signal and lets the server control load. Push (OpenTelemetry/OTLP, remote write)
  suits short-lived jobs and crossing network boundaries. Use agents in each cluster that scrape
  locally and **remote-write** to the central store: pull at the edge, push to the center.
- **Distributors** receive writes, validate them, enforce per-tenant limits (samples/s, series
  count, label length), and shard by **series id** (hash of the metric name and labels) to
  **ingesters**, replicating each series to 3 ingesters.
- Ingesters keep recent data (~2 hours) in an in-memory **head block** with a write-ahead log,
  then cut immutable compressed blocks and upload them to object storage.

---

## 3. Storage

```text
 head (memory + WAL, last ~2 h) ──▶ 2 h blocks (chunks + label index) ──▶ object storage
                                     compactor merges into 12 h / 24 h blocks, dedups replicas,
                                     writes downsampled 5 m and 1 h blocks for long ranges
```

- **Chunks:** per series, ~120 samples compressed together.
- **Label index:** an inverted index from `label=value` to series ids (posting lists). A query
  intersects posting lists to find series, then reads their chunks for the time range.
- **Retention:** delete whole blocks past retention; keep downsampled blocks longer.

Logs use a different store: see 5.4.

---

## 4. High-level design

```text
 Hosts/pods: agent (scrape + collect logs, scrub secrets) ──remote write / OTLP──▶ ┌──────────────┐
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

 Alerting: rule evaluators (separate pool, query recent data) ─▶ Alertmanager (dedup, group, silence, route) ─▶ paging
 Meta-monitoring: an independent small Prometheus outside the platform + dead man's switch
 Logs: agents ─▶ log distributors ─▶ chunk store (labels index + compressed chunks in object storage)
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
- Drop or rewrite high-cardinality labels at the agent (relabeling); normalize paths
  (`/users/123` → `/users/:id`).
- Cardinality dashboards per team, so owners see what they cost.
- High-cardinality data belongs in logs or traces, not metrics.

### 5.2 Queries

- The **query frontend** splits long ranges into day-sized pieces, runs them in parallel, caches
  results for completed days, and enforces per-tenant limits on series touched and bytes read.
- Recent data comes from ingesters (memory); older data from blocks via store gateways that cache
  indexes and hot chunks.
- Ranges longer than a few days automatically use **downsampled** blocks.

### 5.3 Alerting that survives

- Rule evaluation runs in its own pool with priority access to recent data, separate from
  ad hoc queries, so a heavy dashboard cannot delay alerts.
- Alertmanager runs as a small cluster (gossip for dedup) and routes, groups and silences alerts.
- **Who watches the watcher:** an independent monitor outside the platform checks the platform
  itself, and a "dead man's switch" alert that always fires should arrive at an external service;
  if it stops arriving, the alerting path is broken.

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
| Ingest overload | Distributors shed by tenant according to limits; agents buffer and retry |
| Query of death | Frontend limits and timeouts; queries cannot starve rule evaluation |
| Whole platform down | External meta-monitoring pages the platform team |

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
