## System Design Task: URL Shortener (Bitly)

### Problem Statement

Design a URL shortening service like Bitly. Users submit a long URL and get a short one such as
`https://sho.rt/aZ3kP9q`. Anyone opening the short URL is redirected to the long one. Owners can
pick a custom alias, set an expiry, and see click counts.

It is the classic warm-up question, so the bar is a clean, well-justified design: **unique short
codes without collisions, a read path that is almost all cache hits, and abuse handling**.

---

### Functional Requirements

1. Create a short URL for a long URL, optionally with a custom alias and an expiry date.
2. Redirect a short URL to its long URL.
3. Show the owner click counts per day.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| New short URLs | 100M/day |
| Redirects | 100× the creation rate (10B/day) |
| Redirect latency | p99 under 20 ms at the edge region |
| Availability | Redirects 99.99%; creating links can briefly degrade |
| Uniqueness | A short code never points to two different URLs |
| Retention | Links live 5 years unless they expire earlier |

### Out of Scope

QR codes, link-in-bio pages, team management.

---

### What You Should Deliver

1. Requirements, numbers (QPS, storage, code length), API.
2. Data model.
3. High-level design for create and redirect.
4. Deep dives:
   - Generating short codes: hashing vs counters vs random, and collision handling
   - Making the redirect path fast and cheap (cache, CDN, 301 vs 302)
   - Counting clicks without slowing redirects
5. Abuse handling (phishing and malware links), failure handling, MVP → Scale.

---

### Interview Kit

**Read first:** [Solution](../solutions/url-shortener-design.md) · [Caching](../distributed-systems/08-caching-strategies-and-patterns.md) · [Sharding](../distributed-systems/10-sharding-and-consistent-hashing.md) · [Distributed counter](distributed-counter.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. Two users submit the same long URL. Same short code or different? *(Different by default, since owners, expiry and analytics differ; dedup only per owner if asked.)*
2. Your ID counter service is down. Can you still create links? *(Each app server holds a pre-allocated block of IDs.)*
3. Marketing wants click counts to update every second. *(Counts come from an async stream, not from the redirect write path.)*
4. A short link starts pointing to a phishing page after creation. *(Destination re-scanning, interstitial warning, ability to disable a code globally, including in CDN caches.)*
5. Codes must not be guessable. *(Random codes with collision checks, or encrypt sequential IDs.)*

**Must answer (security, privacy, operations):**

- Rate limits for anonymous creation
- What you log on each redirect and for how long
- How you remove a malicious link from every cache within minutes

**Phase it (MVP → Growth → Scale):** MVP: Postgres table with a sequence, base62 encode, Redis cache. Growth: ID blocks per server, CDN-cached redirects with short TTL, click events to a queue. Scale: sharded key-value store, multi-region read replicas, safety scanning pipeline.

Score yourself with the [rubric](README.md#scoring-rubric).
