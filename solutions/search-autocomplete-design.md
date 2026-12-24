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
| Index size | 500M queries × prefixes up to 20 chars ≈ **5B distinct prefixes**; top 10 with inline strings > 1 TB | Store 4-byte query ids plus one string table, materialize only prefixes that get traffic, and answer deep prefixes from a compressed (radix) trie: a few hundred GB across ~10-20 shards, replicated for load. A hot swap needs 2× memory or draining replicas. |

---

## 2. API

```text
GET /suggest?q=new%20yo&lang=en&country=US&limit=10
  → {"prefix": "new yo", "suggestions": ["new york times", "new york weather", ...],
     "next": {"new yor": [...], "new you": [...]}}     lists for the likely next keystrokes (5.2)
  Cache-Control: public, max-age=60, s-maxage=300   1-3 character prefixes
  Cache-Control: public, max-age=60, s-maxage=0     longer prefixes (shared endpoint either way:
                                                    no cookies, no user data)
```

Browsers keep a response 60 s. The CDN keeps 1-3 character prefixes for 5 minutes and passes
longer ones through (`s-maxage=0`), since they repeat less across users. A CDN purge cannot reach
browser caches, so the browser TTL stays short. The CDN strips the `Cookie` header before the
origin and never caches a response carrying `Set-Cookie`, so a session cookie cannot be cached and
served to other users. Client side: debounce (~50-100 ms), cancel in-flight requests when a new keystroke arrives, and cache responses (and their `next` lists) in
the browser by prefix, for the same 60 s.

---

## 3. Data structures

**Trie with top-K at each node.** Each node represents a prefix and stores the best 15-20
completions under it with their scores (trimmed to 10 after serve-time filtering). A lookup walks to the prefix node (length of the prefix steps) and
returns its list. No traversal of the subtree at query time.

**Prefix table (flattened).** Store `prefix → top-K list` in a key-value map for every prefix up
to some length (for example 20 characters). Simpler to shard and replicate, but lists repeat
across prefixes: ~5B prefixes with inline strings is over 1 TB.

Choose a hybrid: a prefix table holding 4-byte query ids (strings in one shared table) for the
prefixes that get traffic, and a compressed radix trie for the long tail of deep prefixes.

---

## 4. High-level design

```text
 Query logs ─▶ Kafka ─┬─▶ daily batch (Spark): normalize, filter, count with time decay,
                      │     build prefix → top-K, safety filtering ─▶ versioned index files ─▶ object storage
                      │
                      └─▶ stream job: counts over the last hour for trending terms ─▶ trending overlay (small)

 Serving nodes: load index version N into memory (by prefix range), hot-swap to N+1 atomically
               (2× memory, or drain a replica, load, rejoin)
 Request: client ─▶ CDN (short prefixes) ─▶ suggest service ─▶ shard for prefix range
          ─▶ merge base list + trending overlay ─▶ kill-switch filter, trim to 10 ─▶ response
 Personal: client merges its own recent searches, or calls /suggest/personal (private, no-store)
```

---

## 5. Deep dives

### 5.1 Building the index

1. Aggregate query logs: normalize (lowercase, trim, unicode normalization), drop queries seen
   from fewer than N distinct users (privacy and noise), drop blocked terms.
2. Score with **time decay** (for example a weighted sum where each day's count is multiplied by
   0.9^age), so old popularity fades.
3. For every prefix of every query, keep the top 20 by score (a map-reduce: emit `(prefix, query,
   score)`, group by prefix, keep a top-20 heap). Skewed prefixes like "a" have millions of
   entries, so use partial top-K combiners on the map side before the shuffle.
4. Write immutable index files per shard, with a version number. Ship to serving nodes, which
   load the new version and swap atomically. Rolling back = loading the previous version.
   Shard boundaries belong to the version: the router moves to version N+1's range map only once
   every N+1 range has loaded replicas, and moves back with a rollback, so a prefix is never sent
   to a node that does not hold it.

### 5.2 Serving

- **Shard by prefix range**, using traffic to choose boundaries (prefixes starting with "s" are
  far busier than "x"), not one shard per letter. Each shard is replicated for read throughput.
- **Caching:** short prefixes (1-3 characters) are the busiest and least specific; cache them at
  the CDN for 5 minutes. Longer prefixes are sent with `s-maxage=0` and served from memory
  directly.
- **Next keystroke:** separate prefetch requests add load. Instead, return the lists for the likely
  child prefixes in the same response, so the next keystroke is answered from the client.

### 5.3 Trending terms

The daily index cannot react to breaking news. A stream job counts queries over the last
15-60 minutes and keeps a small overlay of terms whose current rate is far above their baseline.
The serving layer merges the overlay into the base list (bounded number of slots, for example 2 of
10, dropping duplicates of base entries). Trending terms still go through safety filtering, with
stricter thresholds because they are new.
Bots can pump a term into trending, so the stream counts **distinct users, IPs and ASNs**, not raw
queries, and applies the same distinct-user floor as the daily build.

### 5.4 Safety and personalization

- Blocklists and a classifier at build time; a **serve-time kill switch** list pushed to all nodes
  within minutes to remove a bad suggestion everywhere, plus a CDN purge of every cached 1-3
  character prefix of the phrase (browser copies expire within 60 s). Nodes pull the full list
  before taking traffic, so one that missed a push does not serve the phrase. The list lives
  outside index versions and every entry joins the build blocklist, so a rebuild or a rollback to
  an older version cannot bring the phrase back. Each node stores 15-20 candidates per prefix and
  trims to 10 after filtering, so a removal
  does not leave a short list.
- Personalization: the shared endpoint stays cookieless and cacheable. The client merges the user's
  recent searches itself, or calls a separate `private, no-store` endpoint backed by a per-user
  store. Never show one user's personal searches to others.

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
