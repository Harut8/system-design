# Distributed Message Queue (Kafka-like): Design Document

An interview-length design for the [message queue task](../tasks/message-queue.md). The core idea
is **a replicated, partitioned, append-only log**; almost every other property follows from it.
For Kafka specifics see the [Kafka chapter](../distributed-systems/07-kafka-and-event-streaming.md).

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Ingress | 1M msg/s × 1 KB = 1 GB/s | With replication factor 3, 3 GB/s of disk writes and 2 GB/s of replica traffic across the cluster. |
| Egress | 3 GB/s to consumers | Reads should come from the OS page cache for recent data; sequential I/O everywhere. |
| Retention | 7 days | 1 GB/s × 604,800 s × 3 replicas ≈ **1.8 PB** of disk. Tiered storage changes this sharply. |
| Brokers (I/O) | ~100-200 MB/s of total disk writes (leader + follower) per broker → 3 GB/s ÷ that ≈ 15-30 brokers | Partitions spread across them; each broker leads some and follows others. |
| Brokers (disk) | 1.8 PB ÷ ~20 TB per broker ≈ **90 brokers** | Disk, not I/O, sets the broker count until tiered storage moves old segments to object storage. |

---

## 2. API

```text
Producer:  send(topic, key?, value, headers) → (partition, offset)      batched, compressed, async
Consumer:  subscribe(topics, group_id); poll() → records; commit(offsets) | seek(partition, offset)
Admin:     create_topic(name, partitions, replication_factor, retention, cleanup: delete|compact)
```

Clients fetch cluster metadata (which broker leads which partition) and talk to leaders directly.

---

## 3. Storage on a broker

```text
/data/{topic}-{partition}/
    00000000000000000000.log        segment: records appended in order
    00000000000000000000.index      sparse offset → byte position
    00000000000000000000.timeindex  timestamp → offset
    00000000000001000000.log        next segment (rolled at 1 GB or 1 hour; ~1M records of 1 KB)
```

- Appends only, to the active segment. Reads are sequential from an offset.
- **Retention** deletes whole old segments (cheap), never individual messages.
- **Compaction** rewrites old segments keeping the last record per key (for changelog topics).
- The OS page cache serves recent reads; zero-copy (`sendfile`) sends file bytes straight to the
  socket. This is why a log broker can push GB/s on ordinary disks. With TLS the bytes must be
  encrypted in user space, so zero-copy is lost: budget broker CPU for TLS.

---

## 4. High-level design

```text
 Producers ──▶ partition leader ──replicate──▶ followers (other brokers, other zones)
                    │
 Consumers ◀── fetch from leader (or nearest replica) ── commit offsets to __consumer_offsets topic

 ┌──────────────── Metadata quorum (Raft, 3-5 controller nodes) ────────────────┐
 │ topics, partition → leader + in-sync replicas, broker liveness, configs       │
 └───────────────────────────────────────────────────────────────────────────────┘
 Group coordinator (a broker per group): membership, partition assignment, offsets
 Tiered storage: closed segments copied to object storage; local disk keeps only recent ones
```

---

## 5. Deep dives

### 5.1 Partitioning and ordering

- A topic is split into partitions; each is an independent log. Order is guaranteed **within a
  partition only**.
- The producer picks the partition by `hash(key) % partitions`, so all messages for one key (one
  order, one user) are ordered. Messages without a key are spread for throughput.
- Partition count caps consumer parallelism in a group (one consumer per partition at most).
  Choose it from target throughput ÷ per-partition throughput, with room to grow, because adding
  partitions later changes the key → partition mapping.

### 5.2 Replication and acknowledgements

- Each partition has a **leader** and followers on other brokers (in other zones). Followers fetch
  from the leader. Followers that are caught up form the **in-sync replica set (ISR)**.
- The **high watermark** is one past the last offset replicated to all ISR members; consumers only
  see messages below it. That protects them in a clean failover (ISR ≥ 2, unclean election off).
  If the ISR has shrunk to the leader alone, `acks=1` data is visible at once and can still be lost.
- Producer `acks`:
  - `acks=0`: fire and forget (at-most-once, with `retries=0`).
  - `acks=1`: leader wrote it; lost if the leader dies before followers copy it.
  - `acks=all`: acked once every current ISR member has it; refused if the ISR is below
    `min.insync.replicas` (set 2). The default since Kafka 3.0, with idempotence on. The ack means
    the page cache, not fsync: durability comes from replicas in separate zones.
- **Leader election:** the controller (backed by a Raft quorum for metadata) watches broker
  liveness and promotes an ISR member when a leader dies. Electing a replica outside the ISR
  ("unclean") trades data loss for availability; keep it off by default.

### 5.3 Consumer groups and offsets

- The group coordinator assigns partitions to consumers in the group. When a member joins, leaves
  or stops heartbeating, partitions are **rebalanced**. Cooperative (incremental) rebalancing moves
  only the partitions that must move, instead of stopping the whole group.
- Consumers commit offsets to an internal compacted topic. On restart they resume from the last
  committed offset. Commit after processing (at-least-once), not before (at-most-once).
- A consumer that stalls past `max.poll.interval.ms` loses its partitions but may still finish its
  batch while the new owner reprocesses it. Its late commit is rejected (old generation), but its
  external writes are not: make them conditional on the offset or a version (write only if newer),
  so a late duplicate cannot overwrite newer data.
- **Lag** (latest offset minus committed offset per partition) is the key health metric.

### 5.4 Delivery guarantees

| Guarantee | How |
|---|---|
| At-most-once | Commit offset before processing; `acks=0/1` with `retries=0` |
| At-least-once (default) | `acks=all`, retries, commit after processing; consumers must be idempotent |
| Exactly-once (within the log) | **Idempotent producer** (producer id + epoch + per-partition sequence; leader drops duplicates) plus **transactions** that write output messages and consumer offsets atomically, read with `read_committed` |

Idempotence dedupes only within one producer session: a restarted producer gets a new id, so its
re-sends are duplicates unless it uses a `transactional.id` and commits its input position in the
same transaction (same id, bumped epoch: the old instance's open transaction is aborted and the
"zombie" is fenced; a transaction that already committed is not undone, so only the committed input
position tells the new instance what not to re-send) or the consumer dedupes by an application key.

Exactly-once stops at the log's edge: writing to an external database still needs idempotent
writes (upsert by key) or the outbox pattern.

### 5.5 Log vs work queue

A log is great for fan-out to many consumer groups, replay and ordering. A **work queue**
(RabbitMQ, SQS) is better when each message is a task: per-message acks, a visibility timeout and
redelivery, per-message retry counts, a dead-letter queue, priorities, and consumers that scale
past the partition count. Kafka 4.2+ **share groups** (KIP-932, "Queues for Kafka") give queue
semantics on a topic: per-record acks, delivery counts, consumers beyond the partition count.
Otherwise you emulate it with retry topics and a DLQ topic. Say which model the use case needs
instead of forcing one.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Broker dies | Controller elects new leaders from the ISR in seconds; clients refresh metadata and retry; `acks=all` messages are safe |
| Zone outage | Replicas placed across zones (rack awareness), so every partition keeps a leader candidate |
| Slow follower | Drops out of the ISR; if the ISR shrinks below the minimum, `acks=all` writes fail rather than becoming unsafe |
| Disk full | Retention by size as a backstop; per-tenant quotas; alerts long before |
| Consumer crash | Rebalance; its partitions resume from committed offsets (some reprocessing) |
| Slow consumer | Raise `max.poll.interval.ms` above worst-case batch time; static membership (`group.instance.id`) so restarts don't rebalance |
| Metadata quorum loses a node | Raft keeps working with a majority; spread the 3 (or 5) controllers across 3 zones |

---

## 7. Security and multi-tenancy

- TLS everywhere; authentication (mTLS or SASL/OAuth); ACLs per topic and per consumer group.
- **Quotas** on produce and fetch bytes per authenticated user (not only per `client.id`, which a
  client picks itself), so a runaway producer gets throttled, not the cluster.
- Personal data in an immutable log: use compacted topics with tombstones for deletable data, or
  encrypt per user and delete the key (crypto-shredding); keep retention short where possible.
  A tombstone only removes data after compaction runs (bounded by `max.compaction.lag.ms`) and is
  itself kept for `delete.retention.ms`: set both to meet the legal deadline. Tiered storage does
  not support compacted topics, so those stay on local disk.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Single broker, segment files, consumer offsets | Throughput or durability limits |
| Growth | Partitions across brokers, replication with ISR, controller, group coordinator, `acks=all` + idempotent producer (the default) | Disk cost, multi-tenant noise |
| Scale | Zone-aware placement, transactions, tiered storage, quotas, cross-region mirroring | |

---

## 9. What changes by level

- **Mid:** topics, partitions, consumer groups, offsets.
- **Senior:** ISR, high watermark, `acks` trade-offs, rebalancing, idempotent consumers, log vs queue.
- **Staff:** disk and network sizing, exactly-once boundaries, tiered storage, unclean election
  trade-off, quotas and multi-tenancy, deleting data from an immutable log.
