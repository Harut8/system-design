# Distributed Cache: Design Document

An interview-length design for the [distributed cache task](../tasks/distributed-cache.md). The
interesting parts are less about storing bytes and more about **what happens to everything behind
the cache when it misbehaves**: rebalancing, failover, hot keys and stampedes.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Throughput | 10M ops/s | At ~100K-200K ops/s per single-threaded node (more with multi-threaded I/O), roughly 50-100 primary nodes. |
| Data | 10 TB + ~30-50% overhead (keys, pointers, fragmentation) | At ~128-256 GB usable per node, ~60-100 nodes; with 1 replica each, double that. Throughput and memory give similar node counts here. |
| Latency | < 1 ms p99 | Clients connect directly to the node owning the key (no proxy hop), within the same zone where possible. |
| Network | 10M ops × ~1 KB average = 10 GB/s | Spread across nodes; large values are the risk, so cap value size. |

---

## 2. API

```text
GET key            → value | miss
SET key value TTL
DELETE key
INCR key [by]
MGET keys...       (batched by node in the client)
```

Clients are smart: they hold the cluster map (which node owns which key range) and route directly.

---

## 3. Partitioning

| Scheme | How | Rebalancing |
|---|---|---|
| Modulo (`hash % N`) | Simple | Adding a node remaps almost every key: a cache-wide miss storm |
| Consistent hashing with virtual nodes | Each node owns many points on a ring | Adding a node moves ~1/N of keys, spread evenly thanks to virtual nodes |
| **Hash slots** (Redis Cluster: 16,384 slots) | `slot = CRC16(key) % 16384`; each node owns a set of slots | Move slots one at a time between nodes, with the client redirected (`MOVED`/`ASK`) during migration |

**Choice: hash slots.** Same effect as consistent hashing, but the map is small and explicit, and
moving a slot is a controlled, observable operation. A **cluster manager** (or gossip among nodes)
owns the slot map; clients cache it and refresh on redirects.

---

## 4. High-level design

```text
 App ─▶ client library (slot map, connection pools, near cache, coalescing) ─▶ primary for slot
                                                                         └──▶ replica (reads, optional)
 Cluster manager: slot map, health checks, failover, rebalancing plans
 Primaries replicate asynchronously to replicas in another zone
 Metrics: hit rate, evictions, memory, hot keys per node, latency
```

---

## 5. Deep dives

### 5.1 Replication and failover

- Each primary has one replica in another zone, replicated asynchronously (synchronous replication
  would double latency for a cache; losing a few recent writes is acceptable).
- Health checks detect a dead primary in seconds; the manager promotes the replica and updates the
  slot map. Clients get errors for a moment, refresh the map and continue.
- Without a replica, a dead node means its share of keys miss. The real requirement is that the
  **database behind it** survives that miss rate. Size the database for it, or protect it with
  admission control.

### 5.2 Eviction and memory

- Policies: **LRU** (recency), **LFU** (frequency, better for skewed popularity), TTL-first.
  Approximated LRU/LFU by sampling is what Redis does; exact LRU costs a linked list per key.
- Memory overhead matters: small values carry tens of bytes of key and pointer overhead each, plus
  allocator fragmentation. Plan for 30-50% over raw value size and monitor fragmentation.
- Per-tenant memory limits with separate eviction (or separate clusters for big tenants) stop one
  team's data from evicting another's.

### 5.3 Hot keys

A single key read 1M times per second overloads its node no matter how many nodes exist.
- **Near cache** in the client: keep hot keys in process memory for 1-5 s. Cuts remote reads by
  orders of magnitude, at the cost of a few seconds of staleness.
- **Replicas for reads** of hot slots.
- **Key splitting:** store copies under `key#1..key#N` and read a random one (writes update all).
- Detect hot keys with per-node sampling and expose them on dashboards.

### 5.4 Stampedes

When a popular key expires, thousands of requests miss together and all hit the database.
- **Request coalescing** (single flight): only one request per key per client process fetches from
  the database; others wait for its result.
- **Refill lock:** a short `SET lock:key NX PX` so only one process across the fleet refills; the
  rest serve stale data or wait briefly.
- **Probabilistic early refresh:** refresh a key slightly before expiry with a probability that
  rises as expiry nears, so refreshes spread out.
- **Stale-while-revalidate:** keep serving the old value while one request refreshes it.
- Add jitter to TTLs so keys written together do not expire together.

### 5.5 Consistency with the database

Cache-aside is the default: read → miss → load from DB → `SET` with TTL. On writes, **update the
database, then delete the cache key** (not set it). A race remains: a reader can load the old value
just before the write and set it after the delete. Fixes: short TTLs as a bound, delete again after
a short delay, or drive invalidation from the database's change data capture stream. Say that the
cache is eventually consistent by design and which data must bypass it (balances, inventory counts).

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Node dies | Replica promoted; clients refresh slot map |
| Whole cache cluster restarts empty | Database protection: admission control and rate limits on cache-miss traffic, gradual traffic ramp, cache warmup from a key list |
| Network partition between zones | Clients use the nearest healthy owner; promotion requires a quorum of the manager to avoid two primaries |
| Big value or slow command blocks a node | Value size limits, banned commands (`KEYS *`), slow-log alerts |

---

## 7. Security and multi-tenancy

- TLS in transit, authentication per tenant, key prefixes or separate logical databases per tenant,
  and ACLs on commands.
- Memory and ops/s quotas per tenant; large tenants get dedicated clusters.
- Sensitive data: short TTLs, encryption at the application layer if the cache is shared.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | A few nodes, client-side consistent hashing, no replicas | A node failure hurts the database |
| Growth | Hash slots with a manager, replicas and failover, tenant limits, metrics | Hot keys and stampede incidents |
| Scale | Near cache and coalescing in the client library, zone-aware placement, warmup tooling, dedicated clusters for big tenants | |

---

## 9. What changes by level

- **Mid:** consistent hashing, eviction policies, cache-aside.
- **Senior:** slot migration, replica failover, hot keys, stampede protections, delete-after-write.
- **Staff:** protecting the database from the cache's failure modes, memory overhead planning,
  tenant isolation, and consistency boundaries for data that must not be cached.
