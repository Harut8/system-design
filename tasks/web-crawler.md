## System Design Task: Web Crawler

### Problem Statement

Design a web crawler that downloads billions of pages for a search engine or a dataset for
training models. It starts from seed URLs, follows links, respects site rules, avoids crawling
the same thing twice, and re-crawls pages that change.

The question tests **a large distributed work queue with constraints**: politeness per host,
deduplication of URLs and content, priorities, crawler traps, and recovering from failures
without losing or repeating huge amounts of work.

---

### Functional Requirements

1. Start from seed URLs and discover new URLs from links.
2. Fetch HTML pages and store their content and metadata.
3. Obey `robots.txt` and per-site crawl delays; never overload a site.
4. Skip duplicate URLs and near-duplicate content.
5. Re-crawl pages at a frequency that matches how often they change.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Scale | 10B pages per month |
| Average page | 100 KB HTML (compressed less) |
| Politeness | At most 1 request per second per host by default, less if `robots.txt` says so |
| Freshness | Important pages re-crawled daily; the long tail monthly |
| Robustness | Survive malformed HTML, slow servers, infinite URL spaces (traps) |
| Recovery | A crashed node loses at most minutes of work |

### Out of Scope

Indexing and ranking, JavaScript rendering for every page (mention when you would add it),
image and video crawling.

---

### What You Should Deliver

1. Requirements, numbers (pages/s, bandwidth, storage), and the main components.
2. Data model for the frontier, URL state and stored content.
3. High-level design.
4. Deep dives:
   - The URL frontier: priority and politeness together
   - URL and content deduplication
   - DNS, `robots.txt` and fetching at scale
   - Re-crawl scheduling and crawler traps
5. Failure handling, being a good citizen (identification, opt-out), and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/web-crawler-design.md) · [AI search engine](ai-search-engine.md) (crawling for an AI index) · [Job scheduler](job-scheduler.md) · [Kafka](../distributed-systems/07-kafka-and-event-streaming.md) · [Batch processing](../distributed-systems/23-batch-processing-spark-mapreduce.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. One site has 500M pages and you may fetch it once per second. *(500M pages at 1/s ≈ 16 years: ask the site for a higher rate, use its sitemaps, prioritize within the host; per-host queues keep the rest of the crawl unblocked.)*
2. A calendar page links to the next day forever. *(Trap detection: URL depth and pattern limits, per-host page budgets.)*
3. The same article appears under 50 URLs with tracking parameters. *(URL normalization, canonical tags, content fingerprints such as SimHash.)*
4. A fetcher node dies holding 100K leased URLs. *(Leases expire and the URLs return to the frontier.)*
5. Site owners complain about AI crawlers. *(Honor robots.txt and its AI-specific agents, identify the bot, publish IP ranges, crawl-delay and opt-out.)*

**Must answer (security, privacy, operations):**

- How you identify your crawler and let sites opt out
- Fetching untrusted content safely (parsers, decompression bombs, internal addresses)
- Storing personal data found on pages, and removal requests

**Phase it (MVP → Growth → Scale):** MVP: single-machine crawler with a queue, a seen-set and robots.txt. Growth: distributed fetchers, frontier partitioned by host, DNS cache, content dedup, object storage. Scale: adaptive re-crawl from change rates, trap detection, priority from link analysis, optional rendering for JavaScript-heavy sites.

Score yourself with the [rubric](README.md#scoring-rubric).
