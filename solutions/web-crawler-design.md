# Web Crawler: Design Document

An interview-length design for the [web crawler task](../tasks/web-crawler.md). The interesting
part is the **frontier**: a work queue of billions of URLs that must respect per-host politeness
and priority at the same time.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Pages | 10B/month ≈ 3,900 pages/s average | A fleet of fetchers; each handles hundreds of concurrent connections because most time is spent waiting on servers. |
| Bandwidth | 3,900 × 100 KB ≈ 390 MB/s ≈ 3 Gbps | Modest for a data center; compression helps. |
| Storage | 10B × 100 KB = 1 PB/month raw, ~250 TB compressed | Object storage, partitioned by crawl date. |
| Hosts | Hundreds of millions, very skewed | Politeness per host means most throughput comes from crawling many hosts in parallel. |
| Seen URLs | Tens of billions | URL dedup set must be disk-backed or a large Bloom filter plus an exact store. |

---

## 2. Components

```text
 Seeds ─▶ ┌───────────────────────────────────────────────┐
          │ URL frontier                                    │
          │  front queues by priority ─▶ back queues by host│◀─── new URLs (after dedup + filters)
          │  (host → next allowed fetch time)               │
          └──────────────────────┬────────────────────────┘
                                 │ lease batch of URLs (per host, respecting delay)
                                 ▼
          ┌───────────────┐  ┌──────────────┐  ┌────────────────────┐
          │ Fetchers      │─▶│ DNS cache    │  │ robots.txt cache   │
          │ (async HTTP)  │  └──────────────┘  └────────────────────┘
          └──────┬────────┘
                 │ raw page
                 ▼
          ┌───────────────┐   content fingerprint   ┌──────────────────────┐
          │ Parser        │────────────────────────▶│ Content dedup        │
          │ (links, text) │                         │ (SimHash index)      │
          └──────┬────────┘                         └──────────────────────┘
                 │ store page                  │ extracted links
                 ▼                             ▼
          Object storage (WARC-like)    URL normalizer ─▶ seen-URL check ─▶ frontier
          URL state DB: url → last_fetch, status, content_hash, change_rate, next_fetch
```

---

## 3. Deep dives

### 3.1 The frontier: priority and politeness

The classic structure (from the Mercator crawler) has two layers:

- **Front queues by priority.** New URLs get a priority from signals such as link-based
  importance, domain quality and how overdue a re-crawl is. There are K front queues, one per
  priority band.
- **Back queues by host.** A router moves URLs from front queues into per-host back queues. Each
  host has a "next allowed fetch time" in a heap. A fetcher pops the host whose time has come,
  takes one URL (or a small batch over a kept-alive connection), and the host's next time is set
  to now + crawl delay.

This guarantees politeness (one host is never hammered) while high-priority URLs still go first
within the hosts that are ready.

Distribution: partition the frontier **by host** (hash of the registrable domain) across frontier
nodes. All URLs of a host live on one node, so its politeness is enforced locally without
coordination. Fetchers pull leased batches from frontier nodes; a lease that expires returns the
URLs to the queue.

### 3.2 Deduplication

- **URL normalization** before checking: lowercase host, remove default ports and fragments,
  sort and strip tracking parameters (`utm_*`), resolve relative paths, respect `rel=canonical`.
- **Seen-URL set:** an exact store (key-value, partitioned like the frontier) with a Bloom filter
  in front to answer most "never seen" checks in memory. A Bloom false positive means a URL is
  wrongly skipped, which is acceptable at a tiny rate for a crawler.
- **Content dedup:** an exact hash catches identical pages; **SimHash** (a 64-bit fingerprint
  where similar documents differ in few bits) catches near-duplicates such as the same article
  with different ads. Index fingerprints so "within 3 bits" lookups are fast.

### 3.3 DNS, robots.txt and fetching

- DNS resolution is a hidden bottleneck; run a local caching resolver per fetcher pool and cache
  results by TTL.
- Fetch `robots.txt` per host before any page, cache it for about a day, and obey `Disallow`,
  `Crawl-delay` and user-agent-specific rules (including rules aimed at AI crawlers).
- Fetchers are asynchronous (thousands of concurrent requests per node), with per-request
  timeouts, size limits and a cap on redirects.
- Identify the crawler with a clear User-Agent and a page explaining it; publish IP ranges so
  sites can verify it.

### 3.4 Re-crawl and traps

- Track how often each page changes (compare content hashes across fetches). Schedule the next
  fetch so pages that change daily are fetched about daily and static pages rarely. Use
  conditional requests (`If-Modified-Since`, `ETag`) to make unchanged re-fetches cheap.
- **Traps:** infinite calendars, session ids in URLs, endlessly deep paths. Limits on URL length
  and path depth, per-host page budgets that grow only with evidence of value, and detection of
  repeating path patterns.

---

## 4. Failure handling

| Failure | What happens |
|---|---|
| Fetcher node dies | Its leased URLs return to the frontier when leases expire |
| Frontier node dies | Frontier state is persisted (queues on disk or in a replicated log) and recovered; at most the last checkpoint interval is replayed, dedup absorbs repeats |
| A site is slow or erroring | Back off that host exponentially; mark it unhealthy; do not let it occupy fetcher connections |
| Parser crash on bad HTML | Parsers are sandboxed and stateless; the page is marked failed and skipped |

---

## 5. Safety and being a good citizen

- Block fetches to private and internal IP ranges and to cloud metadata addresses after DNS
  resolution (a public hostname can resolve to an internal address).
- Limit decompressed size to stop compression bombs.
- Honor opt-out signals and removal requests; keep a suppression list that the frontier checks.
- Personal data in crawled pages follows the downstream product's retention and deletion rules.

---

## 6. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | One machine: queue, seen-set, robots.txt, async fetch | Throughput limit of one node |
| Growth | Frontier partitioned by host, fetcher fleet, DNS cache, content dedup, object storage | Freshness and wasted crawl budget |
| Scale | Change-rate re-crawl scheduling, trap detection, priority from link analysis, selective JS rendering | |

---

## 7. What changes by level

- **Mid:** BFS with a queue, a seen-set, robots.txt.
- **Senior:** priority + politeness frontier, partition by host, URL normalization, SimHash,
  leases.
- **Staff:** crawl budget economics, re-crawl from change rates, traps, SSRF-style safety,
  and the relationship with site owners.
