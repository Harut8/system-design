## System Design Task: Metrics and Logging Platform

### Problem Statement

Design the monitoring platform for a company with 50,000 hosts and thousands of services: it
collects metrics and logs, stores them, answers dashboard and ad hoc queries, and fires alerts
when something breaks. Think Prometheus/Mimir or Datadog for metrics, Loki or Elasticsearch for logs.

The question tests **write-heavy time-series storage**: high ingest rates, compression, label
indexes and cardinality, retention and downsampling, and an alerting path that must keep working
when everything else is on fire.

---

### Functional Requirements

1. Collect metrics (counters, gauges, histograms) with labels from hosts, containers and services.
2. Collect application logs with labels (service, pod, level).
3. Query metrics over time with aggregation (`sum by (service) (rate(errors[5m]))`); query logs by
   labels and text.
4. Dashboards and alert rules; alerts route to on-call with deduplication and silencing.
5. Retention: raw metrics 15 days, downsampled 1 year; logs 30 days.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Active metric series | 100M (50K hosts × ~2,000 series) |
| Sample rate | One sample per series every 15 s ≈ 6.7M samples/s |
| Logs | 10 TB/day |
| Query latency | Dashboard queries p99 under 2 s over the last 24 hours |
| Alert evaluation | Every 30-60 s (30 s for paging rules); an alert fires within 2 minutes of the condition |
| Availability | Alerting must keep working during partial outages of the platform itself |

### Out of Scope

Distributed tracing (mention how it would join), APM agents, business analytics.

---

### What You Should Deliver

1. Requirements, numbers (bytes per sample, storage per day), API.
2. Ingest path: push vs pull, buffering, sharding by series.
3. Storage: time-series blocks, compression, label index; logs store.
4. Deep dives:
   - Cardinality: what it is, why it breaks systems, how you limit it
   - Query path: fan-out, caching, downsampling
   - Alerting that survives the platform's own outages
   - Logs: full-text index vs label index + compressed chunks
5. Multi-tenancy, cost controls, failure handling, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/metrics-monitoring-design.md) · [SRE track roadmap](../sre-observability/ROADMAP.md) · [Metrics storage](../sre-observability/06-metrics-storage.md) · [Logs storage](../sre-observability/07-logs-storage.md) · [Alerting](../sre-observability/12-alerting.md) · [Cardinality and cost](../sre-observability/18-cardinality-and-cost.md) · [Time-series DB in Go](../databases/20-time-series-database-golang.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. A team adds `user_id` as a label and series count jumps 50×. *(Per-tenant series limits at ingest, reject or drop the label, cardinality reports.)*
2. The metrics cluster is down during an incident. *(Alerting runs on a separate, simpler path; meta-monitoring from outside; dead man's switch.)*
3. Someone queries 1 year of raw data for 10,000 series. *(Downsampled blocks, query limits, splitting by time and caching.)*
4. Log volume doubles overnight from debug logging. *(Per-service quotas, sampling, drop rules at the collector.)*
5. Add traces. *(Separate store keyed by trace id, tail sampling, exemplars linking metrics to traces.)*

**Must answer (security, privacy, operations):**

- Secrets and personal data in logs: scrubbing at the collector, access control, retention
- Tenant isolation: one team's query should not slow another team's alerts

**Phase it (MVP → Growth → Scale):** MVP: Prometheus per cluster, Loki or Elasticsearch for logs, Grafana, Alertmanager. Growth: remote write to a horizontally scalable store with object-storage blocks, global query layer, per-team limits. Scale: multi-tenant ingest with sharding and replication, downsampling, query caching, cost reporting per team.

Score yourself with the [rubric](README.md#scoring-rubric).
