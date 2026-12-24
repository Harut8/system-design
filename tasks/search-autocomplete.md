## System Design Task: Search Autocomplete (Typeahead)

### Problem Statement

Design the autocomplete box of a search engine or a large app: as the user types, show the top 10
completions for the prefix, ranked by popularity, updated as tastes change, fast enough to keep up
with typing.

The question tests **precomputation for very fast reads**: tries with top-K at each node, splitting
the work between an offline builder and an online server, sharding by prefix, and caching at
every layer.

---

### Functional Requirements

1. Given a prefix, return up to 10 suggested queries ranked by popularity.
2. Suggestions reflect recent trends within an hour (a breaking news term should appear quickly).
3. Filter offensive and unsafe suggestions.
4. Optional: personalize with the user's own recent searches; support multiple languages.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Searches | 1B/day, about 6 suggestion requests per search after debouncing |
| Request rate | ~70K/s average, ~200K/s peak |
| Latency | p99 under 50 ms server-side; the whole round trip feels instant (< 100 ms) |
| Corpus | Hundreds of millions of distinct past queries |
| Freshness | Trending terms within ~1 hour; the full ranking rebuilt daily |

### Out of Scope

The search results page, spelling correction beyond simple fuzzy matching, ads in suggestions.

---

### What You Should Deliver

1. Requirements, numbers, API.
2. Data structures: trie with top-K per node vs prefix table.
3. High-level design: offline builder, online serving, trending path.
4. Deep dives:
   - Building and shipping the suggestion index
   - Serving: memory layout, sharding by prefix, caching
   - Freshness for trending queries
   - Filtering and personalization
5. Failure handling and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/search-autocomplete-design.md) · [Top-K trending](top-k.md) · [Twitter search](twitter-search.md) · [Caching](../distributed-systems/08-caching-strategies-and-patterns.md) · [Batch processing](../distributed-systems/23-batch-processing-spark-mapreduce.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. Every keystroke sends a request. *(Client debounce, browser cache, returning the next level's lists in the same response, CDN for short prefixes.)*
2. The prefix "a" has 50M completions. *(Top-K is precomputed per node; never compute at query time.)*
3. A celebrity dies and the term must appear within minutes. *(Streaming counts over a short window merged with the daily index.)*
4. One shard gets all prefixes starting with "s". *(Split by prefix ranges based on traffic, not by first letter.)*
5. Suggestions must never show an offensive phrase. *(Blocklist and classifier at build time and a fast kill switch at serve time.)*

**Must answer (security, privacy, operations):**

- Not leaking one user's private searches as suggestions to others (minimum counts, distinct users)
- How a bad suggestion is removed globally within minutes

**Phase it (MVP → Growth → Scale):** MVP: SQL `LIKE 'prefix%'` on a popular-queries table with an index, cached. Growth: offline-built trie with top-K per node served from memory, daily rebuild. Scale: prefix-range sharding, trending overlay from a stream, personalization, multiple languages.

Score yourself with the [rubric](README.md#scoring-rubric).
