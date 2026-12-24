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

**Data model:**

```text
frontier      per frontier node, on disk or in a replicated log:
                front queues (priority band → url_ids)
                back queues  (host → url_ids), host heap (host → next_allowed_at)
                leases       (host, fetcher_id, lease_token, expires_at)
ip_limiter    shared (e.g. Redis), checked at fetch time: resolved IP → next_allowed_at
url_state     KV keyed by normalized-URL hash, partitioned by host: url, host, priority, status,
              last_fetch, http_status, etag/last_modified, content_hash, simhash, change_rate, next_fetch
host_state    host → error/backoff state, page budget
robots        origin (scheme, host, port) → robots.txt (+ fetched_at), crawl delay
content       object storage, WARC-like files by crawl date: url, fetch time, headers, body;
              the url_state row points to (file, offset)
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
  to now + crawl delay. A fetcher holding a batch **paces it at the crawl delay**, with one
  request in flight per host and the delay counted from the end of the previous response; it
  never fires the batch back-to-back, and a slow server is never sent overlapping requests.

This guarantees politeness (one host is never hammered) while high-priority URLs still go first
within the hosts that are ready.

Distribution: partition the frontier **by host** (hash of the registrable domain) across frontier
nodes. All URLs of a host live on one node, so its politeness is enforced locally without
coordination. Fetchers lease **a host** (with a batch of its URLs) from frontier nodes; while the
lease is held no other fetcher gets that host. The lease is at least batch size × crawl delay +
timeouts, renewed by heartbeat, so a slow fetcher does not lose it and cause parallel fetches. A
fetcher that cannot renew stops sending requests before its lease runs out (it times the lease
from when it asked), so an expired lease never overlaps the next holder's fetches. A lease that
expires returns the URLs to the queue; results commit with the lease's fencing token, so a late
write from the old holder is rejected.

Shared hosting puts thousands of hosts behind one IP, so politeness per host is not enough: also
limit requests per **resolved IP**. That limit cannot be enforced on the frontier node: hosts
behind one IP hash to different nodes, and the IP is known only after DNS. So the fetcher checks
a shared limiter keyed by IP (a "next allowed time" per IP) after resolving and before every
request, not just every new connection (keep-alive must not skip it); if the IP is not ready,
it waits or returns the URL to its host queue. (Alternative: route fetches to fetchers by IP
hash.) Per-host politeness stays local to the frontier node.

### 3.2 Deduplication

- **URL normalization** before checking: lowercase host, remove default ports and fragments,
  sort and strip tracking parameters (`utm_*`), resolve relative paths. `rel=canonical` is known
  only after fetching and can be spoofed across domains, so apply it at the content-dedup stage
  and only for same-site targets.
- **Seen-URL set:** an exact store (key-value, partitioned like the frontier) with a Bloom filter
  in front. A Bloom **negative** means definitely new: skip the exact lookup. A Bloom **positive**
  may be false, so confirm it in the exact store. New URLs need no disk read (only the insert), and none are
  wrongly skipped; only a Bloom-only design (no exact store) loses URLs to false positives. After
  a restart the Bloom filter is rebuilt from (or checkpointed with) the exact store: a filter that
  missed inserts would call seen URLs "definitely new" and crawl them twice.
- **Content dedup:** an exact hash catches identical pages; **SimHash** (a 64-bit fingerprint
  where similar documents differ in few bits) catches near-duplicates such as the same article
  with different ads. Index fingerprints so "within 3 bits" lookups are fast.

### 3.3 DNS, robots.txt and fetching

- DNS resolution is a hidden bottleneck; run a local caching resolver per fetcher pool and cache
  results by TTL.
- Fetch `robots.txt` per origin (scheme + host + port) before any page and obey `Disallow`,
  `Allow` and user-agent-specific rules (including rules aimed at AI crawlers). RFC 9309 rules:

  | Case | Rule |
  |---|---|
  | 4xx other than 429 (missing) | No restrictions: crawl allowed |
  | 429 (too many requests) | Treat as 5xx (Google does) |
  | 5xx or unreachable | Assume everything is disallowed; after a long outage (e.g. 30 days) use a cached copy or treat it as missing |
  | Redirects | Follow at least 5 |
  | Size | Parse limit of at least 500 KiB (Google stops at 500 KiB) |
  | Cache | At most 24 h, unless the file is unreachable |

  `Crawl-delay` is not in RFC 9309 (Google ignores it); we honor it, per the requirements.
- Fetchers are asynchronous (thousands of concurrent requests per node), with per-request
  timeouts, size limits and a cap on redirects. A redirect to another host is not followed
  inline: its target goes through normalization, dedup and the frontier like any new URL, so it
  gets that host's robots.txt check and politeness. Same-host redirects are followed within the
  lease, after a robots check of the new path.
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
| Frontier node dies | Frontier state is persisted (queues on disk or in a replicated log) and recovered; at most the last checkpoint interval is replayed. Replayed inserts are already in the seen-set, so replay bypasses the seen-check (or the seen-set and frontier are checkpointed from the same log); otherwise those URLs are lost. Leases granted after the checkpoint are unknown, so the recovered node grants none until the maximum lease time has passed (old holders stop when renewals fail) and issues fencing tokens from a new epoch |
| A site is slow or erroring | Back off that host exponentially (honor `Retry-After` on 429 and 503); mark it unhealthy; do not let it occupy fetcher connections |
| Parser crash on bad HTML | Parsers are sandboxed and stateless; the page is marked failed and skipped |

---

## 5. Safety and being a good citizen

- Block fetches to private and internal IP ranges and to cloud metadata addresses after DNS
  resolution (a public hostname can resolve to an internal address). Connect to the IP that was
  checked, not the hostname again (DNS rebinding); re-check every redirect hop and allow only
  `http` and `https` on each; cover IPv6
  (`::ffff:`-mapped IPv4, `fc00::/7`, `fe80::/10`) and decimal or octal IP literals.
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
