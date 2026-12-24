---
description: >-
  How system design interviews work in late 2026, what each level is judged
  on, the order to study these notes in, and a question bank that shows which
  commonly asked problems have a worked solution here.
---

# Interview Prep (late 2026)

The rest of this site goes deep. This page is the short path for an interview: what the loop
looks like now, how you are judged, what to read in which order, and which questions to practise.
Sources and their dates are at the end. Company formats change often and vary by team, so confirm
yours with the recruiter.

---

## What changed in the loop (2025-26)

| Change | What to do about it |
|---|---|
| **AI-enabled coding rounds.** Meta piloted them in mid-2025 and, from late 2025, uses a 60-minute CoderPad round with a built-in AI assistant and a multi-file codebase in place of one classic coding round. It is judged on problem solving, code quality and how well you check the AI's output. | Practise reading unfamiliar code and verifying generated code. Most design rounds still run without AI, but Meta is trialling AI-enabled ones (next row). |
| **AI-enabled design rounds.** Some Meta candidates in spring 2026 were told both design rounds would run in CoderPad with the same AI assistant, with the architecture written as Mermaid instead of drawn in Excalidraw. Most loops still use Excalidraw; varies by team. | Be able to sketch boxes and arrows as Mermaid (`flowchart LR`) as fast as you draw them. |
| **In-person rounds are back.** Google said in June 2025 it would bring back at least one in-person round to check fundamentals (interviewing.io reports a pilot); Cisco and McKinsey also brought back face-to-face interviews for part of hiring. | Practise on a whiteboard or paper with no autocomplete and no notes. |
| **Product Architecture vs System Design.** Meta runs both. Product Architecture leans on APIs, user flows and the data model; System Design leans on scale and internals. Both are scored on problem navigation, solution design, technical excellence and communication. | Prepare one approach and shift the emphasis to match the round. |
| **AI and LLM systems questions.** AI labs ask about inference batching, GPU utilisation and moving model weights to thousands of GPUs. Companies shipping AI ask about RAG, agents, evaluation, cost and prompt injection. | See the [AI and LLM part of the question bank](#ai-and-llm-systems). |
| **Design-doc review prompts.** Candidates report being handed a flawed design doc (for example a batch inference service) and asked to find the failures and fix them. | Practise by reading a solution on this site and listing what breaks under load, failure and abuse before reading its failure section. |
| **Reasoning over recall.** Interviewers change a constraint mid-design and come back to earlier answers to check consistency. Hello Interview reports that some recent Meta behavioral rounds include a question or two on how you have used AI on your team. | Work the curveballs in each task's Interview Kit out loud. |

---

## How each level is judged

| | Mid-level | Senior | Staff+ |
|---|---|---|---|
| **Breadth vs depth** | Broad; explain any box you add and why it is there | Fundamentals assumed; depth in about two areas, backed by real experience | Depth across several areas; teaching the interviewer something is a plus |
| **Who drives** | You lead requirements, API and high-level design; the interviewer leads later | You steer and keep the discussion on the solution | You lead almost the whole hour, as a peer |
| **Trade-offs** | Not expected to find the hard parts alone | Name what makes this system hard early, and the limits of your own design | Anticipate problems before they are asked; propose new approaches |

Staff-level signals that interviewers look for:

- **Find the crux fast.** Name the hard part early, shortcut the easy parts, come back to the hard part.
- **Cut complexity.** Ask how much scale is really needed; start with the simplest design that meets it.
- **Decide.** Pick one option with a reason and say when you would switch. Listing three options
  and waiting for the interviewer to choose reads as a lower level.
- **Skip the basics.** Explaining how a load balancer works wastes time at this level.

The [scoring rubric](tasks/README.md#scoring-rubric) turns these into seven scored rows.

---

## Learning path

Follow the steps in order. Each links the chapters and worked problems on this site that cover it.

### 1. The framework and the numbers (day 1)

- [System Design Guide](SYSTEM-DESIGN-GUIDE.md): the framework, the questions to ask, latency and
  capacity numbers. Estimate only the numbers that change a decision.
- [How to practice](tasks/README.md#how-to-practice): the 45-minute shape and the rubric.

### 2. Core concepts (week 1)

| Concept | Read |
|---|---|
| API design | [API design patterns](solutions/api-design-patterns.md) |
| Data modeling and indexes | [Database design best practices](solutions/database-design-best-practices.md), [indexing internals](databases/06-indexing-internals.md) |
| Caching | [Caching strategies](distributed-systems/08-caching-strategies-and-patterns.md) |
| Sharding and consistent hashing | [Sharding](distributed-systems/10-sharding-and-consistent-hashing.md) |
| Replication, consistency, CAP and PACELC | [System models](distributed-systems/00-primitives-and-system-models.md), [replication](distributed-systems/04-replication-and-consistency.md) |
| Networking, HTTP, gRPC, WebSocket | [Networking and protocols](distributed-systems/17-networking-protocols-and-communication.md) |
| Queues and event streams | [Kafka and event streaming](distributed-systems/07-kafka-and-event-streaming.md) |

These chapters are long. For interview prep, read each one's opening section and the parts you
cannot explain yet, then move on.

### 3. Patterns that recur across questions (weeks 2-3)

| Pattern | On this site | Questions that use it |
|---|---|---|
| Scaling reads | [Caching](distributed-systems/08-caching-strategies-and-patterns.md), [Instagram feed](tasks/instagram-feed.md) | Feeds, profiles, URL shortener |
| Scaling writes, hot keys | [Sharding](distributed-systems/10-sharding-and-consistent-hashing.md), [distributed counter](tasks/distributed-counter.md) | Likes, metrics, leaderboards |
| Contention (many buyers, one seat) | [Transactions](databases/05-transactions-and-concurrency.md), [locks and fencing](distributed-systems/03-consensus-raft-and-distributed-locking.md), worked in [Ticketmaster](tasks/ticketmaster.md) | Ticketmaster, flash sale, auction, Uber matching |
| Multi-step processes | [Sagas, outbox, idempotency](distributed-systems/06-distributed-transactions-sagas-outbox-idempotency.md), [workflow orchestration](tasks/workflow-orchestration.md) | Payments, orders, onboarding |
| Long-running jobs | [Job scheduler](tasks/job-scheduler.md), [DAG orchestration](tasks/dag-pipeline-orchestration.md) | Video processing, reports, LeetCode judging |
| Real-time updates to clients | WebSocket section of [networking](distributed-systems/17-networking-protocols-and-communication.md); polling vs SSE vs WebSocket, routing to the server holding a connection, and presence in [WhatsApp](solutions/whatsapp-chat-design.md#2-transport-and-api) | Chat, live comments, online chess, notifications |
| Large files (blobs) | Presigned URLs, multipart and resumable upload, chunking and sync in [Dropbox](tasks/dropbox.md); transcoding and CDN delivery in [YouTube](tasks/youtube.md) | Dropbox, YouTube, Instagram uploads |
| Geospatial search | Geohash vs quadtree vs S2/H3 compared in [Uber](solutions/uber-design.md#51-indexing-moving-points); Redis GEO in [in-memory databases](databases/10-in-memory-databases.md) | Uber, Yelp, Tinder, delivery |
| Counting and top-K at scale | [Stream processing](distributed-systems/22-stream-processing-flink-watermarks-eos.md), [ad click aggregator](tasks/ad-click-aggregator.md), [top-K](tasks/top-k.md) | Ad click aggregator, top-K songs, trending |
| Search | [Twitter search](tasks/twitter-search.md), [autocomplete](tasks/search-autocomplete.md) | Post search, typeahead |
| Rate limiting and overload | [Rate limiter](tasks/api-gateway-rate-limiter.md), [resilience](distributed-systems/33-resilience-patterns-circuit-breakers.md), [load control](distributed-systems/34-adaptive-load-control-and-backpressure.md) | Any public API, flash sale |
| Collaborative editing | OT vs CRDT in [Google Docs](tasks/google-docs.md); CRDTs in [multi-region](distributed-systems/36-multi-region-active-active-and-geo-replication.md) | Google Docs, whiteboards |

### 4. Key technologies, two minutes each (week 3)

For each, be able to say what it is good at, where it breaks and what you would use instead:
PostgreSQL ([OLTP internals](databases/07-oltp-databases.md)), Redis
([in-memory databases](databases/10-in-memory-databases.md)), Kafka
([event streaming](distributed-systems/07-kafka-and-event-streaming.md)), Flink
([stream processing](distributed-systems/22-stream-processing-flink-watermarks-eos.md)),
Cassandra and DynamoDB ([distributed databases](databases/19-distributed-databases-deep-dive.md)),
Elasticsearch ([Twitter search](solutions/twitter-search-design.md)), etcd and ZooKeeper
([consensus](distributed-systems/03-consensus-raft-and-distributed-locking.md)), and durable
execution engines like Temporal ([workflow orchestration](solutions/workflow-orchestration-design.md)).

### 5. Senior and staff deep dives (week 4)

[SLOs and error budgets](distributed-systems/35-reliability-math-slos-and-error-budgets.md),
[multi-region](distributed-systems/36-multi-region-active-active-and-geo-replication.md),
[disaster recovery](distributed-systems/38-disaster-recovery-backups-rpo-rto.md),
[production debugging](distributed-systems/37-distributed-systems-debugging.md),
[observability mental models](sre-observability/00-mental-models.md), and
[identity](identity/00-mental-models.md) for the security part of every answer.

### 6. AI and LLM systems (if the role touches AI)

[RAG mental models](ai-rag/00-mental-models.md),
[hybrid retrieval](ai-rag/04-retrieval-hybrid-and-reranking.md),
[context engineering](ai-rag/06-context-engineering.md),
[evaluation](ai-rag/08-evaluation-methodology.md),
[guardrails and prompt injection](ai-rag/17-safety-guardrails-and-prompt-injection.md),
[agent orchestration](ai-rag/22-agent-orchestration-patterns.md),
[model gateway](ai-rag/23-multi-llm-model-gateway.md),
[LLM inference observability](gpu-observability/14-llm-inference-observability.md),
then the AI tasks below.

### 7. Practice (the whole time)

Work the [design tasks](tasks/README.md) timed and out loud, then score yourself. Do at least two
mock interviews with a person before the real one. Practise once on paper and once with Mermaid.

The depth tracks (CPython internals, Kubernetes internals, and the formal verification and BFT
phases of the [distributed systems roadmap](distributed-systems/README.md)) are for the job and
for staff deep dives. Most interviews will not test them.

---

## Question bank

Gathered from the most cited 2026 question lists (see Sources). "Partly" means a task here covers
the core of it but not the whole question.

### Classic product and infrastructure

| Question | Main patterns | On this site |
|---|---|---|
| URL shortener (Bitly) | ID generation, read scaling | [Yes](tasks/url-shortener.md) |
| Dropbox / file sync | Blobs, chunking, sync | [Yes](tasks/dropbox.md) |
| Yelp / nearby places | Geospatial | Partly: geo index in [Uber](tasks/uber.md) |
| Local delivery | Geospatial, inventory | Partly: [Uber](tasks/uber.md) |
| Ticketmaster / ticket booking | Contention, reservations with a timeout | [Yes](tasks/ticketmaster.md) |
| Flash sale | Contention, overload | Partly: [Ticketmaster](tasks/ticketmaster.md) (waiting room, holds) |
| Online auction | Contention, real-time | Partly: [Ticketmaster](tasks/ticketmaster.md), [WhatsApp](tasks/whatsapp-chat.md) |
| Instagram / news feed | Fan-out, caching | [Yes](tasks/instagram-feed.md) |
| Tinder | Geospatial, matching | Partly: [Uber](tasks/uber.md) |
| LeetCode / online judge | Sandboxed code execution, queues | [Yes](tasks/leetcode.md) |
| WhatsApp / chat | Real-time, delivery guarantees, presence | [Yes](tasks/whatsapp-chat.md) |
| Live comments | Real-time fan-out | Partly: [WhatsApp](tasks/whatsapp-chat.md) |
| Notification system | Fan-out, push providers, preferences | [Yes](tasks/notification-system.md) |
| Distributed cache | Sharding, eviction, replication, stampedes | [Yes](tasks/distributed-cache.md) |
| Rate limiter | Token bucket, distributed limits | [Yes](tasks/api-gateway-rate-limiter.md) |
| Job scheduler | Leases, retries, fairness | [Yes](tasks/job-scheduler.md) |
| YouTube | Blobs, transcoding, CDN | [Yes](tasks/youtube.md) |
| Top-K songs / videos | Stream aggregation, sketches | [Yes](tasks/top-k.md) |
| Game leaderboard | Sorted sets, sharded ranking | [Yes](tasks/leaderboard.md) |
| Ad click aggregator | Stream processing, exactly-once counts, reconciliation | [Yes](tasks/ad-click-aggregator.md) |
| Metrics monitoring and logging | Time-series ingest, cardinality, alerting | [Yes](tasks/metrics-monitoring.md) |
| Uber | Geospatial, matching, contention | [Yes](tasks/uber.md) |
| Robinhood / trading | Order flow, market data | [Yes](tasks/ibkr-trading-platform.md) |
| Google Docs | OT or CRDT, real-time | [Yes](tasks/google-docs.md) |
| Web crawler | Frontier, politeness, dedup | [Yes](tasks/web-crawler.md) |
| Post search | Inverted index, real-time ingest | [Yes](tasks/twitter-search.md) |
| Search autocomplete | Precomputed top-K, prefix sharding | [Yes](tasks/search-autocomplete.md) |
| Distributed message queue (Kafka-like) | Partitioned log, replication, consumer groups | [Yes](tasks/message-queue.md) |
| Webhook delivery | Outbox, retries, per-endpoint isolation | [Yes](tasks/webhook-delivery.md) |
| Video conferencing (Zoom) | WebRTC, SFU, NAT traversal | [Yes](tasks/video-conferencing.md) |
| Slack / Discord | Chat plus large channels and fan-out | Partly: [WhatsApp](tasks/whatsapp-chat.md) |
| Netflix | Video delivery, CDN | Partly: [YouTube](tasks/youtube.md) |
| Hotel or restaurant reservation | Contention, holds | Partly: [Ticketmaster](tasks/ticketmaster.md) |
| Payment system | Idempotency, ledger, reconciliation | [Yes](tasks/payment-system.md) |
| Online chess | Real-time, game state | Partly: [WhatsApp](tasks/whatsapp-chat.md) (connections), [Google Docs](tasks/google-docs.md) (one owner per session) |
| Price tracker, news aggregator, Strava | Scheduled crawling, feeds, geo | Not yet |
| Distributed counter, key-value store, feature store, DAG and workflow orchestration | | [Yes](tasks/README.md) |

### AI and LLM systems

| Question | Main patterns | On this site |
|---|---|---|
| Design ChatGPT (the chat product) | Token streaming, reconnects, GPU scheduling, per-tier fairness, long-conversation cost | [Yes](tasks/chatgpt.md) |
| LLM inference API and request batching | Continuous batching, KV cache, GPU utilisation | [Yes](tasks/ml-inference-platform.md) |
| Distribute 500 GB of model weights to 1,000 GPU workers | Bandwidth lower bounds, peer-to-peer fan-out | Not yet |
| Prompt playground | Saved prompts, edit conflicts, revocable share links | Not yet |
| Enterprise RAG with ACLs | Hybrid retrieval, reranking, permissions | [Yes](tasks/rag-platform.md) |
| Agent harness and evaluation | Durable runs, tools, evals | [Yes](tasks/agent-orchestration.md), [evaluation](tasks/ai-observability-evaluation.md) |
| Content moderation (text, image, video) | Classifier cascades, human review queues | Not yet |
| Fine-tuning platform | Data pipelines, GPU scheduling, model registry | Not yet |
| Image or video generation service | GPU fleet, queues, long-running jobs | Not yet |
| Recommendation system | Two-tower retrieval, ranking | [Yes](tasks/recommendation-system.md) |
| AI search, LLM gateway, tool platform, agent platform | | [Yes](tasks/README.md) |
| Review a flawed design doc | Finding failure, scaling and abuse gaps | Not yet (practise on any solution here) |

---

## Scenario questions

Senior and staff loops often skip "design X" and ask "how would you..." about a live system. Answer
these as you would in an incident review: what you check first, what you change, and how you make
it safe. The last column links where this site covers it.

| Scenario | What a strong answer covers | Read |
|---|---|---|
| Traffic jumps 100× in minutes | Shed load at the edge before it reaches the database, keep the critical path working, queue what can wait, autoscale with warm capacity, and stop retries from multiplying the spike | [Load control](distributed-systems/34-adaptive-load-control-and-backpressure.md), [Ticketmaster waiting room](solutions/ticketmaster-design.md#52-surviving-the-on-sale-virtual-waiting-room) |
| p99 latency keeps rising | Break it down by endpoint, dependency and host before guessing; look for queueing (utilization near saturation), GC pauses, lock waits, slow downstreams and retries; prove it with traces and profiles | [Debugging](distributed-systems/37-distributed-systems-debugging.md), [profiling](sre-observability/09-profiling.md) |
| A downstream dependency goes down | Timeouts on every call, a circuit breaker, a fallback or degraded response, retry budgets, and bulkheads so one dependency cannot take every thread | [Resilience patterns](distributed-systems/33-resilience-patterns-circuit-breakers.md) |
| Prevent cascading failures | Deadlines that shrink as requests travel, retries at one layer only, load shedding by priority, and limits on queue sizes | [Resilience patterns](distributed-systems/33-resilience-patterns-circuit-breakers.md), [load control](distributed-systems/34-adaptive-load-control-and-backpressure.md) |
| Database contention | Find the hot rows or locks (lock wait stats, slow query log), shorten transactions, change the access pattern (queues, batching, sharded counters), and only then add hardware | [Latches and locks](databases/17-latches-and-locks-internals.md), [SQL performance](databases/15-sql-performance-deep-dive.md), [distributed counter](solutions/distributed-counter-design.md) |
| Zero-downtime schema migration | Expand and contract: add new structure, dual write or backfill in batches, switch reads, then remove the old; never a long table lock | [SQL performance](databases/15-sql-performance-deep-dive.md), [job scheduler deep dive](solutions/job-scheduler-postgres-deep-dive.md) |
| Split a database without downtime | Pick the split key, copy with change data capture, verify with shadow reads, cut over writes per tenant or shard with a short freeze, keep a rollback path | [Sharding](distributed-systems/10-sharding-and-consistent-hashing.md), [database design](solutions/database-design-best-practices.md) |
| Rebalance a cluster or fix uneven data | Consistent hashing or many small partitions moved one at a time, throttled copying, and a fix for hot keys (salting, splitting) | [Sharding](distributed-systems/10-sharding-and-consistent-hashing.md) |
| Database failover during active transactions | What the client sees (connection errors, unknown commit outcome), why idempotent retries matter, and synchronous vs asynchronous replicas (data loss window) | [Leader election](databases/16-failure-detection-and-leader-election.md), [replication](distributed-systems/04-replication-and-consistency.md) |
| Prevent duplicate financial transactions | Idempotency keys end to end, unique constraints, a state machine with an "unknown" state, reconciliation against the provider | [Payment system](solutions/payment-system-design.md) |
| Guarantee webhook delivery | Outbox, retries with backoff for days, signatures, per-endpoint queues so one slow customer cannot block others, a replay UI | [Webhook delivery](solutions/webhook-delivery-design.md), [sagas, outbox, idempotency](distributed-systems/06-distributed-transactions-sagas-outbox-idempotency.md) |
| Move from synchronous to asynchronous processing | Accept and return 202, queue with an outbox, idempotent consumers, a status endpoint or callback, dead-letter queue and alerts on its size | [Sagas, outbox, idempotency](distributed-systems/06-distributed-transactions-sagas-outbox-idempotency.md), [Kafka](distributed-systems/07-kafka-and-event-streaming.md) |
| Millions of delayed jobs | A time-indexed store (bucketed by due time), leases instead of locks, workers that pick due jobs in batches, and fairness between tenants | [Job scheduler](solutions/job-scheduler-postgres-deep-dive.md) |
| Graceful shutdown of workers | Stop taking new work on SIGTERM, finish or hand back leased work, drain connections, and a deadline after which work is safely retried elsewhere | [Job scheduler: graceful shutdown](solutions/job-scheduler-postgres-deep-dive.md#graceful-shutdown--drain), [Pod termination sequence](kubernetes/11-pod-internals.md#14-the-termination-sequence) |
| Monolith to microservices | Only split for a reason (team autonomy, scaling, isolation); start with a modular monolith, carve out one service behind a façade (strangler pattern), give it its own data, and accept the new failure modes | Not covered here yet |
| A service uses too much memory or CPU | Measure first with a profiler, find the allocation or hot path, fix the algorithm or data layout before adding instances | [Profiling](sre-observability/09-profiling.md), [Python internals](python-mastery/README.md) |
| Recover automatically from partial failures | Health checks that reflect real ability to serve, automatic replacement, idempotent retries, reconciliation loops that compare desired and actual state | [Disaster recovery](distributed-systems/38-disaster-recovery-backups-rpo-rto.md), [debugging](distributed-systems/37-distributed-systems-debugging.md) |
| A region goes down | RPO and RTO targets, what replicates synchronously, how traffic moves (DNS, anycast), and how you practise failover | [Multi-region](distributed-systems/36-multi-region-active-active-and-geo-replication.md), [disaster recovery](distributed-systems/38-disaster-recovery-backups-rpo-rto.md) |

---

## Sources

Checked on 24 December 2026.

- Hello Interview, [Meta E6 interview guide](https://www.hellointerview.com/guides/meta/e6) (2026): loop structure, Product Architecture vs System Design, AI-enabled coding from late 2025, AI-enabled design rounds using Mermaid (candidate reports, spring 2026), AI questions in behavioral rounds, most asked questions.
- Hello Interview, [problem breakdowns](https://www.hellointerview.com/learn/system-design/problem-breakdowns/overview) (2026): the 32 common questions and the core concepts, technologies and patterns list.
- Hello Interview, [delivery framework](https://www.hellointerview.com/learn/system-design/in-a-hurry/delivery): estimate only when it changes the design.
- Hello Interview, [numbers to know](https://www.hellointerview.com/learn/system-design/core-concepts/numbers-to-know) (2026 figures): single-machine capacity and latency.
- Hello Interview, [what is expected at each level](https://www.hellointerview.com/blog/the-system-design-interview-what-is-expected-at-each-level) and [staff-level system design](https://www.hellointerview.com/blog/staff-level-system-design).
- 404 Media, [Meta is going to let job candidates use AI during coding tests](https://www.404media.co/meta-is-going-to-let-job-candidates-use-ai-during-coding-tests/) (July 2025), and CoderPad, [AI in the interview is not cheating](https://coderpad.io/blog/hiring-developers/ai-in-the-interview-is-not-cheating-it-is-the-job-according-to-meta/) (30 Oct 2025).
- Axios, [Companies embrace in-person interviews](https://www.axios.com/2025/08/12/in-person-job-interview-artificial-intelligence) (12 Aug 2025).
- interviewing.io, [How is AI changing interview processes](https://interviewing.io/blog/how-is-ai-changing-interview-processes-not-much-and-a-whole-lot) (updated after Oct 2025).
- igotanoffer, [Generative AI system design interview](https://igotanoffer.com/en/advice/generative-ai-system-design-interview) (updated 30 Apr 2026).
- PracHub candidate-reported question lists for [Anthropic system design](https://prachub.com/companies/anthropic/categories/system-design) and [OpenAI ML system design](https://prachub.com/companies/openai/categories/ml-system-design) (entries dated Jul 2025 to Dec 2026). Self-reported by candidates, not confirmed by the companies.
- ByteByteGo, [Generative AI System Design Interview](https://blog.bytebytego.com/p/our-new-book-generative-ai-system) (book, Nov 2024).
