# Collaborative Editor (Google Docs): Design Document

An interview-length design for the [collaborative editor task](../tasks/google-docs.md). The core
is **concurrent edits to one shared document**: how they converge, who decides the order, and how
the history is stored.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Open documents at peak | 10M | Each needs an in-memory session somewhere; at ~100 KB of state each, ~1 TB of RAM across the session tier. |
| Editors per document | 1-5 typical, 100 max | Per-document fan-out is small; one server can own a document. |
| Ops per active editor | A few per second while typing (batched per ~100 ms) | Low per document; total maybe 1-5M ops/s globally at peak, spread across many owners. |
| Latency | Local instant, remote typically < 200 ms (p99 < 500 ms) | Optimistic local apply; one network hop to the owner and one back out. |

The decision to state early: **every open document has exactly one owner process** that orders
its operations. This makes OT simple and correct, and the scale works because documents are
independent.

---

## 2. Client protocol

```text
WebSocket /docs/{doc_id}/session          (after an HTTP auth check for the doc)
client → server  OPS     {client_id, op_id, base_rev, ops: [insert(pos, text, attrs) | delete(pos, len) | format(...)]}
                 CURSOR  {client_id, rev, selection}
server → client  ACK     {op_id, rev}                         your ops are committed at rev
                 REMOTE  {rev, client_id, ops}                someone else's ops, already transformed
                 PRESENCE{client_id, user, rev, selection}
HTTP: GET /docs/{id}/history?cursor= , POST /docs/{id}/restore {rev}, sharing endpoints
```

Each client has **at most one `OPS` batch in flight**. The server transforms a batch only over
ops committed since `base_rev`, so a second unacknowledged batch, whose positions already assume
the first batch is applied, would be transformed over the first batch again and land in the wrong
place. Further edits are buffered (and transformed over arriving `REMOTE` ops) until the `ACK`,
then sent as one batch with `base_rev` = the latest rev the client has applied, which is at least
the acknowledged rev (as in Jupiter, Wave and ot.js).

---

## 3. Storage

```text
documents   (doc_id PK, owner_id, title, current_rev, latest_snapshot_rev, region, acl_version)
op_log      (doc_id, rev) PK → {client_id, op_id, ops, user_id, ts}         append-only
snapshots   (doc_id, rev) → full document state (object storage for big docs)
acl         (doc_id, principal) → role
```

Loading a document = latest snapshot + ops after it. A snapshot every ~1,000 ops, and when the
last session closes, keeps load time bounded and means ops only move to cold storage (§5.5) once
a snapshot covers them. The op log doubles as the audit trail and version history.

---

## 4. High-level design

```text
 Editors ══WebSocket══▶ ┌──────────────┐  route by doc_id  ┌─────────────────────────────┐
                        │ Edge gateway │──────────────────▶│ Document session server     │
                        └──────────────┘  (owner lookup)   │ (owns doc: in-memory state, │
                               ▲                           │  OT, rev counter, presence) │
                               │ REMOTE / ACK              └──────┬───────────────┬──────┘
                               └──────────────────────────────────┘               │
                                                      append ops (sync)            │ snapshot every N ops
                                                               ▼                   ▼
                                                     ┌──────────────┐     ┌─────────────────┐
                                                     │ Op log store │     │ Snapshot store  │
                                                     └──────────────┘     └─────────────────┘
 Owner registry (etcd/ZooKeeper or a leased table): doc_id → session server, with a lease
```

---

## 5. Deep dives

### 5.1 OT vs CRDT

Both make concurrent edits converge while preserving intent; they put the complexity in different
places.

**Operational transformation (OT).** Each op is expressed against a revision. When an op based on
rev 10 reaches the owner at rev 12, the owner **transforms** it over ops 11 and 12. Example: the
document is `abc`; Alice inserts `X` at position 1 (`aXbc`), Bob concurrently deletes position 0.
If Bob's delete commits first, Alice's insert is transformed to position 0, giving `Xbc` for
everyone. Two inserts at the same position need a deterministic tie-break: the op committed
first goes left. A client transforming an incoming `REMOTE` op against its own pending ops uses
the same rule, since the remote op is always committed before them, so every editor gets the
same text. The owner assigns a single total order, so the transform rules only need to handle a
client vs the server, which is much simpler than peer-to-peer OT.

**CRDTs** (for example sequence CRDTs as in Yjs or Automerge) give every character a unique,
ordered id, so inserts and deletes commute and any replica can merge any other's ops in any order
without a central server.

| | OT with a central owner | CRDT |
|---|---|---|
| Needs a server to order ops | Yes | No (good for offline-first and peer-to-peer) |
| Metadata overhead | Low (positions) | Higher (ids per character, tombstones) unless compacted |
| Complexity | Transform functions per op type, but only client-server | Data structure design, garbage collection of tombstones |
| Offline for hours | Transform a long queue on reconnect; works, can be costly | Natural |
| Used by | Google Docs (server-ordered OT) | Many newer editors and local-first apps |

**Choice for this design: OT with one owner per document**, because we already need a server for
access control, history and audit, and it keeps per-character overhead low. Say that a CRDT is the
better choice if offline-first or peer-to-peer editing is a core requirement.

### 5.2 One owner per document

- When a client opens a document, the gateway looks up the owner in the **owner registry**. If
  there is none, it picks a session server (consistent hashing on `doc_id` with load awareness)
  and that server acquires a **lease** on the document.
- The owner keeps the document in memory, assigns revisions, appends ops to the log **before**
  acknowledging, transforms incoming ops, and broadcasts them.
- Leases have a fencing number; the op log rejects appends from an owner with a stale fencing
  number, so a paused old owner cannot write after a new one took over.
- Place the owner in the region closest to most editors; move it (graceful handoff) if the
  editor mix changes. A document with data residency is placed only inside its pinned region
  (§7), even if most editors are elsewhere.

### 5.3 Client behavior, offline and reconnects

- The client applies its own ops immediately (optimistic), sends them in small batches (one in
  flight at a time, §2), and keeps a queue of **unacknowledged** and buffered ops. Incoming remote ops are transformed against that queue so the
  local view stays consistent.
- Every op has an `op_id`, and the op log stores it. A batch whose `ACK` was lost may already be
  committed: the owner looks for its `op_id` among the ops after its `base_rev` and, if found,
  re-sends the `ACK` with that rev instead of applying it twice. The client likewise treats its
  own `op_id` in the catch-up ops as the `ACK`, not as a remote op to transform over. So
  resending after a reconnect is safe.
- Offline: the queue grows with `base_rev` fixed; on reconnect the client fetches ops since
  `base_rev`, transforms its queue over them, and sends. If `base_rev` is older than the hot op
  log, the missing ops must come from cold storage (§5.5), which is slow, and transforming a
  long offline queue over many thousands of ops is impractical. So the client replays cold ops
  when there are few, and only when there are too many falls back: a three-way merge of the
  client's document and the current one, with the `base_rev` version (from snapshots) as the
  common ancestor, so others' edits are not reverted; then show a "your changes were merged"
  notice.

### 5.4 Presence and cursors

Cursors are **ephemeral**: kept in the owner's memory, broadcast to editors at most every ~100 ms,
never written to the op log. Each cursor carries the rev it is based on (§2); the owner and every
receiver transform it over the ops since then (and a receiver over its own pending ops) so it
stays on the right character.

### 5.5 Version history

Named versions point to a revision. Restoring a version is a new op that replaces the content, so
history stays append-only and nobody's work is destroyed by a restore. Snapshots only speed up
loading. After ~30 days the raw op log moves to cold storage instead of being deleted, and is
kept as long as audit retention requires, so "who changed what" can always be answered.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Session server crashes | Lease expires (seconds); a new owner loads snapshot + log; clients reconnect and resend unacked ops; dedup by op_id |
| Op log write slow | Owner stops acknowledging; clients keep editing locally; their queue grows; backpressure via a "saving..." indicator |
| Network partition between client and owner | Client works offline; merges on reconnect |
| Split-brain owners | Fencing number on op log appends rejects the stale owner |
| Huge document | Load in sections; snapshot per section; cap document size |

---

## 7. Security and access

- Access is checked at session open and on each op batch against the cached ACL version; when an
  editor is removed, the owner drops their session and rejects further ops immediately.
- Per-client rate limits on op volume and size; reject pastes over a size limit.
- Data residency: the document's region pins where snapshots, logs and the owner run.
- Encryption at rest; admin access audited.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Paragraph-level locking or last-writer-wins, autosave | Users overwrite each other |
| Growth | OT with one owner per doc, op log + snapshots, WebSocket, presence | Popular docs with thousands of viewers; offline demand |
| Scale | Owner placement by region, viewer fan-out tier, offline merging, CRDT where offline-first matters | |

---

## 9. What changes by level

- **Mid:** WebSocket updates, a central server, storing versions.
- **Senior:** explains OT with an example, one owner per document, op log + snapshots, unacked op
  queue, idempotent ops.
- **Staff:** OT vs CRDT trade-off tied to requirements, leases with fencing, owner placement
  across regions, viewer fan-out, history and audit design.
