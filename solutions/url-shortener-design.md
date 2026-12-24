# URL Shortener (Bitly): Design Document

An interview-length design for the [URL shortener task](../tasks/url-shortener.md). Simple
problem, so the bar is precision: the code scheme, the arithmetic, and a read path that barely
touches the database.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Creates | 100M/day ≈ 1.2K/s (peak ~3K/s) | Writes are easy for one database; the ID scheme is the interesting part. |
| Redirects | 10B/day ≈ 115K/s (peak ~300K/s) | Almost all must be served from cache or CDN. |
| Total links | 100M × 365 × 5 ≈ 180B | Code length: base62 with 7 characters = 62⁷ ≈ 3.5 trillion, so 7 characters is plenty (about 5% used after 5 years). |
| Row size | ~500 bytes (URL + metadata) | 180B × 500 B ≈ 90 TB over 5 years: sharded key-value store, not one box. |
| Hot set | A small fraction of links gets most clicks | A cache of the top few hundred million links (~100 GB) covers most traffic. |

---

## 2. API

```text
POST /links          {long_url, custom_alias?, expires_at?}  (auth or anonymous with rate limit)
                     → 201 {short_url, code}
GET  /{code}         → 302 Location: long_url   | 404 | 410 (expired, disabled or deleted)
GET  /links/{code}/stats?from=&to=                       owner only
DELETE /links/{code}                                     owner only
```

**302 vs 301:** a 301 is cacheable by default (RFC 9110), and without `Cache-Control` browsers may
keep it indefinitely, so later clicks never reach us (no analytics, no way to disable a bad link
for people who already visited). A 302 is not cached unless headers say so. Use **302** (or 307)
with `Cache-Control: public, s-maxage=300, max-age=0`: the CDN keeps it for 5 minutes (tunable,
anywhere from about 1 to 5), browsers do not. Cap the TTL at `expires_at − now`. A 301 with the same headers behaves alike;
the status code matters less than `Cache-Control`.

---

## 3. Data model

```text
links  (code PK, long_url, owner_id?, created_at, expires_at?, status: active | disabled | deleted)
       key-value access by code only → DynamoDB/Cassandra or Postgres sharded by code
owner_links (owner_id, created_at, code)        secondary index for "my links"
click_counts (code, day) → count                OLAP or wide-column, written by the stream job
```

---

## 4. High-level design

```text
 Create:  Client ─▶ API ─▶ ID allocator (blocks) ─▶ encode base62 ─▶ links store
                                       │
                                       └─▶ async: safety scan of long_url

 Redirect: Browser ─▶ CDN (302 cached ~1-5 min) ─miss─▶ Redirect service ─▶ Redis ─miss─▶ links store
                       │
                       └─▶ CDN logs (every redirect, hit or miss) ─▶ Kafka ─▶ counter job ─▶ click_counts
```

---

## 5. Deep dives

### 5.1 Generating codes

| Scheme | How | Good | Bad |
|---|---|---|---|
| Hash the URL (MD5/SHA, take 7 chars) | Deterministic | Same URL → same code | Collisions must be detected and resolved; same URL from two owners collides by design |
| **Counter + base62** | A global sequence, encoded | No collisions, short codes | Predictable (enumerable); the counter is a coordination point |
| Random 7 chars + insert-if-absent | Generate, `INSERT ... IF NOT EXISTS` | Unguessable | Retry on collision: about 5% of inserts by year 5 (180B of 3.5T used); use 8 characters if random |

**Choice: counter with block allocation, optionally obfuscated.** An ID allocator (a row in a
database or a key in etcd, advanced with a conditional write and committed before the block is
handed out, so a failover never hands out the same block twice) hands each app server a block of
about 1M IDs and the server fetches the next block when half is used. At ~150 creates/s per
server a block lasts about 2 hours (a 10,000-ID block would last about a minute). Servers encode IDs locally with no coordination per
request, and a crashed server only wastes its unused block, negligible against 3.5T. If codes must
be unguessable, pass the ID through a format-preserving permutation (a small block cipher over the
62⁷ space) before encoding, so codes are unique and look random.

Custom aliases go through the same table. Generated codes can land anywhere in the 7-character
space, so a custom alias must be at least 8 characters or contain `-`, which generated codes never
do. Aliases use letters, digits and `-` only, so none can shadow a path like `/favicon.ico`.
Every insert, generated or custom, is conditional; a taken alias returns 409.

### 5.2 The redirect path

- **CDN first:** cache 302 responses at the edge for 1-5 minutes. Popular links are served
  without reaching our servers. Short TTL keeps takedowns and expiries effective.
- **Redis next:** `code → long_url, status, expires_at`, LRU, sized for the hot set. Cache misses
  for nonexistent codes too (negative caching for a few seconds) so scanners cannot hammer the
  store. Creating a link deletes its key in Redis, so a code probed just before it existed does
  not keep returning 404. 404s are not cached at the CDN (`Cache-Control: no-store`, or at most
  `s-maxage=5`), so creates need no CDN purge: purging on every create (~3K/s at peak) would
  exceed many CDNs' purge rate limits. Purges are kept for rare events like takedowns.
- Disabling or deleting a link updates the store, then deletes the Redis key, then (for takedowns)
  purges the CDN; in that order, because a purge before the Redis delete would refill the CDN from
  a Redis entry that still says active. Positive Redis entries also carry a TTL of a few minutes,
  so a cache fill that read the store just before the change heals on its own. Owner deletes
  reach the CDN within its TTL.
- **Store last:** a key-value lookup by primary key, single-digit milliseconds.
- Expiry is checked on read (410). A background job later replaces expired and deleted rows with a
  tombstone (code, status) and drops the long URL; a code is never reused, so nobody can re-register
  an old link that is still printed or shared somewhere and point it at a phishing page.

### 5.3 Counting clicks

The redirect writes nothing synchronously. Every redirect passes through the CDN, cache hit or
miss, so CDN logs of 302 responses (not 404s or 410s) are the single source of clicks: they are
streamed to Kafka as click events (code, timestamp, coarse country, referrer domain, request id).
Counting origin events as well would count every cache miss twice; if the redirect service also
emits events, the stream job dedupes on the CDN's request id. A stream job aggregates per `(code, day)` and upserts counts.
See the [ad click aggregator](ad-click-aggregator-design.md) for exact counting if counts are billed.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| ID allocator down | Servers keep using their current blocks; creation stops only after blocks run out (roughly 1-3 hours at ~150 creates/s per server) |
| Redis down | Redirects fall through to the store; store sized to take full read load briefly, or CDN absorbs most |
| Store region down | Read replicas in other regions serve redirects; creation fails over or waits |
| Kafka down | Redirects keep working; CDN log delivery retries or the logs are replayed from storage later, so counts catch up |

---

## 7. Security and abuse

- Scan long URLs at creation and periodically after (destinations change) against safe-browsing
  lists; disable codes that turn malicious and purge them from the CDN.
- Show an interstitial warning for suspicious links instead of redirecting.
- Rate limit anonymous creation per IP and require accounts above a threshold.
- Do not reflect the long URL into HTML without escaping; validate schemes (`http`/`https` only,
  no `javascript:`).
- Log minimal click data; hash IPs; keep raw logs briefly.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Postgres with a sequence, base62, Redis | Storage growth, need for multi-region reads |
| Growth | ID blocks, CDN caching with short TTL, click events via Kafka | Table beyond one node |
| Scale | Sharded key-value store, multi-region replicas, safety rescans | |

---

## 9. What changes by level

- **Mid:** base62 arithmetic, a cache, 301 vs 302.
- **Senior:** block-allocated IDs, unguessable codes, negative caching, async click counting.
- **Staff:** CDN TTL vs takedown speed, abuse pipeline, the 90 TB storage plan, and saying where
  this simple design does not need more.
