# Search Autocomplete (Typeahead): Design Document

An interview-length design for the [autocomplete task](../tasks/search-autocomplete.md). The
pattern is **do the work before the request arrives**: build ranked answers offline, serve them
from memory, and cache everywhere.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Requests | ~70K/s average, ~200K/s peak | Must be a memory lookup, not a computation. |
| Latency | < 50 ms p99 server-side | No database on the hot path. |
| Distinct queries | ~500M after filtering rare ones | Too many to rank at query time; rank offline. |
| Index size | Prefixes × top 10 suggestions: roughly tens of GB | Fits in memory across a handful of shards, replicated for load. |

---

## 2. API

```text
GET /suggest?q=new%20yo&lang=en&country=US&limit=10
  → {"prefix": "new yo", "suggestions": ["new york times", "new york weather", ...]}
  Cache-Control: public, max-age=300   (for non-personalized responses)
```

Client side: debounce (~50-100 ms), cancel in-flight requests when a new keystroke arrives, and
cache responses in the browser by prefix.

---

## 3. Data structures

**Trie with top-K at each node.** Each node represents a prefix and stores the 10 best completions
under it with their scores. A lookup walks to the prefix node (length of the prefix steps) and
returns its list. No traversal of the subtree at query time.

**Prefix table (flattened).** Store `prefix → top-10 list` in a key-value map for every prefix up
to some length (for example 20 characters). Simpler to shard and replicate; uses more memory
because lists repeat across prefixes, but memory is cheap at this size. Most production systems
end up with something like this, built offline.

Choose the prefix table for simplicity unless memory forces the trie.

---

## 4. High-level design

```text
 Query logs ─▶ Kafka ─┬─▶ daily batch (Spark): normalize, filter, count with time decay,
                      │     build prefix → top-K, safety filtering ─▶ versioned index files ─▶ object storage
                      │
                      └─▶ stream job: counts over the last hour for trending terms ─▶ trending overlay (small)

 Serving nodes: load index version N into memory (by prefix range), hot-swap to N+1 atomically
 Request: client ─▶ CDN (short prefixes) ─▶ suggest service ─▶ shard for prefix range
          ─▶ merge base list + trending overlay + (optional) user history ─▶ blocklist check ─▶ response
```

---

## 5. Deep dives

### 5.1 Building the index

1. Aggregate query logs: normalize (lowercase, trim, unicode normalization), drop queries seen
   from fewer than N distinct users (privacy and noise), drop blocked terms.
2. Score with **time decay** (for example a weighted sum where each day's count is multiplied by
   0.9^age), so old popularity fades.
3. For every prefix of every query, keep the top 10 by score (a map-reduce: emit `(prefix, query,
   score)`, group by prefix, keep a top-10 heap).
4. Write immutable index files per shard, with a version number. Ship to serving nodes, which
   load the new version and swap atomically. Rolling back = loading the previous version.

### 5.2 Serving

- **Shard by prefix range**, using traffic to choose boundaries (prefixes starting with "s" are
  far busier than "x"), not one shard per letter. Each shard is replicated for read throughput.
- **Caching:** short prefixes (1-3 characters) are the busiest and least specific; cache them at
  the CDN for minutes. Longer prefixes are served from memory directly.
- **Prefetch:** return suggestions for the current prefix and quietly prefetch the likely next
  prefixes, so the next keystroke is a browser cache hit.

### 5.3 Trending terms

The daily index cannot react to breaking news. A stream job counts queries over the last
15-60 minutes and keeps a small overlay of terms whose current rate is far above their baseline.
The serving layer merges the overlay into the base list (bounded number of slots, for example 2 of
10). Trending terms still go through safety filtering, with stricter thresholds because they are new.

### 5.4 Safety and personalization

- Blocklists and a classifier at build time; a **serve-time kill switch** list pushed to all nodes
  within minutes to remove a bad suggestion everywhere, plus CDN purge.
- Personalization: the client or a per-user store holds the user's recent searches; the service
  boosts matching ones. Never show one user's personal searches to others.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Serving node dies | Replicas of the same prefix range take the traffic |
| Bad index version | Health checks on load (size, sample queries); roll back to the previous version |
| Trending job down | Base index still serves; only freshness suffers |
| Overload | Return cached or shorter lists; autocomplete is optional, so degrading quietly is fine |

---

## 7. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Popular-queries table, prefix index, cache | Latency at scale |
| Growth | Offline-built prefix table in memory, daily rebuild, CDN for short prefixes | News freshness complaints |
| Scale | Prefix-range shards by traffic, trending overlay, personalization, languages | |

---

## 8. What changes by level

- **Mid:** trie with top-K per node, caching, debounce.
- **Senior:** offline build vs online serve, versioned index swaps, prefix-range sharding, trending overlay.
- **Staff:** privacy thresholds, safety kill switch, cost of memory vs complexity, merge policy
  between base and trending.
