## System Design Task: Distributed Cache

### Problem Statement

Design a distributed in-memory cache service, like a managed Redis or Memcached cluster, that
many teams use in front of their databases. It must serve millions of reads per second with
sub-millisecond latency, scale out by adding nodes, and survive node failures without sending a
flood of traffic to the databases behind it.

The question tests **partitioning and failure behavior of a cache**: hashing keys to nodes,
replication, eviction, hot keys, stampedes, and how a cache failure can take down the systems it
protects.

---

### Functional Requirements

1. `GET`, `SET` with TTL, `DELETE`, and atomic `INCR`; values up to 1 MB.
2. Add or remove nodes without downtime.
3. Evict entries when memory is full.
4. Multiple tenants (teams) with separate namespaces and limits.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Throughput | 10M operations/s across the cluster |
| Latency | p99 under 1 ms within a zone |
| Data | 10 TB of cached data |
| Availability | A node failure causes no outage; hit rate recovers within minutes |
| Consistency | Cache may be briefly stale; it must never return another key's value |

### Out of Scope

Persistence as a database (this is a cache), complex data structures beyond counters (mention
Redis types).

---

### What You Should Deliver

1. Requirements, numbers (nodes, memory, network), API.
2. Partitioning scheme and client routing.
3. High-level design.
4. Deep dives:
   - Consistent hashing vs hash slots, and rebalancing
   - Replication and failover
   - Eviction policies and memory overhead
   - Hot keys and cache stampedes
   - Keeping the cache consistent with the database
5. Failure handling, multi-tenancy, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/distributed-cache-design.md) · [Caching strategies](../distributed-systems/08-caching-strategies-and-patterns.md) · [Sharding and consistent hashing](../distributed-systems/10-sharding-and-consistent-hashing.md) · [In-memory databases](../databases/10-in-memory-databases.md) · [Key-value store](key-value-store.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. One key gets 1M reads/s. *(Client-side near cache with a short TTL, read replicas for that key, or key splitting.)*
2. A popular key expires and 50,000 requests miss at once. *(Request coalescing, a lock per key for the refill, early probabilistic refresh, serve stale while revalidating.)*
3. A node holding 5% of keys dies at peak. *(Replica promotion; if no replica, 5% of all reads now miss, which at a 95% hit rate roughly doubles database load; it must survive that or be protected by admission control.)*
4. Add 10 nodes. How much data moves? *(About 10/(N+10) of keys, ≈9% at N=100, with consistent hashing or slot moves; migrated slot by slot.)*
5. A team writes to the database then the cache, and readers see old values. *(Delete the cache key after the write, or update from change data capture; watch the race with concurrent reads.)*

**Must answer (security, privacy, operations):**

- Tenant isolation: memory limits, separate namespaces, no cross-tenant reads
- Sensitive data in the cache: encryption in transit, TTLs, who can read

**Phase it (MVP → Growth → Scale):** MVP: a few Redis nodes with client-side consistent hashing. Growth: hash slots with a cluster manager, replicas and automatic failover, per-tenant limits. Scale: near caches for hot keys, stampede protection in the client library, zone-aware placement, cache warmup tooling.

Score yourself with the [rubric](README.md#scoring-rubric).
