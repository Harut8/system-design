## System Design Task: Distributed Message Queue (Kafka-like)

### Problem Statement

Design a distributed message queue that other teams use to move events between services: producers
publish messages to topics, consumers read them in order and at their own pace, and nothing is
lost when brokers fail. Think Kafka, or a managed equivalent.

The question tests **the log as a building block**: partitioned append-only logs, replication and
leader election, consumer groups and offsets, delivery guarantees, and what changes if the system
is a work queue (RabbitMQ/SQS style) instead of a log.

---

### Functional Requirements

1. Create topics with a number of partitions and a retention period (time or size).
2. Producers publish messages with an optional key; messages with the same key stay in order.
3. Consumers in a group share a topic's partitions; each message is processed by one member of
   the group; different groups each get every message.
4. Consumers commit their position (offset) and can rewind to replay.
5. Delete messages after retention; optionally keep only the latest value per key (compaction).

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Throughput | 1M messages/s in, 3M/s out across all consumers, ~1 KB each |
| Latency | Publish acknowledged in under 10 ms p99 within a zone; end-to-end under 100 ms |
| Durability | An acknowledged message survives the loss of any one broker (or one zone) |
| Retention | 7 days by default, some topics forever |
| Availability | Survives a broker and a zone failure without manual action |

### Out of Scope

Schema registry, stream processing, cross-region replication (mention it).

---

### What You Should Deliver

1. Requirements, numbers (bandwidth and disk), API.
2. Storage layout on a broker.
3. High-level design: brokers, controller/metadata, clients.
4. Deep dives:
   - Partitioning and ordering
   - Replication, acknowledgements and leader election
   - Consumer groups, offsets, rebalancing
   - Delivery guarantees: at-most-once, at-least-once, exactly-once
   - Log vs work queue: when you would build per-message acks and redelivery instead
5. Failure handling, multi-tenancy limits, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/message-queue-design.md) · [Kafka and event streaming](../distributed-systems/07-kafka-and-event-streaming.md) · [Write-ahead log](../databases/14-write-ahead-log-internals.md) · [Consensus and Raft](../distributed-systems/03-consensus-raft-and-distributed-locking.md) · [Replication](../distributed-systems/04-replication-and-consistency.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. A producer retries after a timeout and the message appears twice. *(Idempotent producer: producer id plus sequence numbers per partition, deduplicated by the leader. That covers one producer session only; across restarts use a `transactional.id` with the input position committed in the same transaction (epoch fences zombies) or dedupe by application key.)*
2. The partition leader dies right after acknowledging with `acks=1`. *(That message can be lost; `acks=all` with a minimum in-sync replica count prevents it.)*
3. One consumer in a group is slow and its partitions pile up. *(More partitions or more consumers; consumer lag alerts; do not let one slow member trigger constant rebalances: tune `max.poll.interval.ms`, static membership with `group.instance.id`.)*
4. A team wants each message processed once with per-message retry and a dead-letter queue. *(That is a work queue: per-message acks and visibility timeouts; on Kafka 4.2+ share groups, otherwise a retry-topic pattern on top of the log.)*
5. Disk costs explode with 1-year retention. *(Tiered storage: old segments move to object storage.)*

**Must answer (security, privacy, operations):**

- Authentication and per-topic access control for producers and consumers
- Quotas so one tenant cannot saturate the cluster
- Deleting personal data from an immutable log (compaction with tombstones, or encryption with per-user keys)

**Phase it (MVP → Growth → Scale):** MVP: one broker writing segments to disk, offsets per consumer group. Growth: partitions across brokers, leader/follower replication with an in-sync set, a controller for metadata, consumer group coordinator, idempotent producers (`acks=all` + idempotence is the default since Kafka 3.0). Scale: rack/zone-aware placement, transactions, tiered storage, quotas, cross-region mirroring.

Score yourself with the [rubric](README.md#scoring-rubric).
