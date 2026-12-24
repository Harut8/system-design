## System Design Task: Collaborative Editor (Google Docs)

### Problem Statement

Design a collaborative document editor like Google Docs. Several people edit the same document
at the same time, see each other's changes and cursors within a fraction of a second, and never
lose an edit, even when someone's connection drops or they edit offline.

The question tests **concurrent edits to shared state**: operational transformation (OT) vs
CRDTs, a single owner per document, an operation log with snapshots, and real-time fan-out.

---

### Functional Requirements

1. Create, open and edit rich-text documents.
2. Up to 100 people edit one document at the same time; changes appear for others typically within 200 ms (p99 < 500 ms).
3. See other editors' cursors and selections.
4. Keep working offline; changes merge when back online.
5. Browse version history and restore an earlier version.
6. Share with view, comment or edit access.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Documents | 1B stored, ~10M open at peak |
| Concurrent editors per document | Typically 1-5, up to 100 |
| Latency | Local edits apply instantly; remote edits visible p99 < 500 ms |
| Convergence | All editors end up with the same document after edits stop |
| Durability | An acknowledged edit is never lost |
| Intent | Concurrent edits keep what each user meant (inserting a word does not land mid-way through someone else's word) |

### Out of Scope

Spreadsheets and slides, comments threading UI, rendering and layout.

---

### What You Should Deliver

1. Requirements, the numbers that matter, the API and the client protocol.
2. How a document and its history are stored.
3. High-level design.
4. Deep dives:
   - OT vs CRDT: how concurrent edits converge, and which you would choose
   - Routing every editor of a document to one session owner
   - Offline edits and reconnects
   - Version history and snapshotting
5. Failure handling, access control, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/google-docs-design.md) · [WhatsApp chat](whatsapp-chat.md) (real-time delivery) · [Multi-region and CRDTs](../distributed-systems/36-multi-region-active-active-and-geo-replication.md) · [Replication and consistency](../distributed-systems/04-replication-and-consistency.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. Alice deletes a paragraph while Bob types inside it. *(Transform Bob's insert against the delete: it is dropped or moved to the deletion point, by a defined rule.)*
2. The server that owns a busy document crashes. *(Lease expires, another server loads snapshot + log; clients resend unacknowledged ops with their ids.)*
3. A user edits offline on a plane for 5 hours. *(Client keeps ops against its base revision; on reconnect the server transforms them over everything since, or CRDT merge.)*
4. A document is opened by 5,000 viewers during an all-hands. *(Editors stay on the owner; viewers get a fan-out tier with batched updates.)*
5. Legal wants a full audit of who changed what. *(The op log is the audit trail; keep it, compact only for loading speed.)*

**Must answer (security, privacy, operations):**

- How access changes (removing an editor) take effect on open sessions
- Size limits and abuse (scripts that paste megabytes per second)
- Data residency for documents of customers in the EU

**Phase it (MVP → Growth → Scale):** MVP: last-writer-wins per paragraph with locking, autosave. Growth: OT with a single owner per document, op log + snapshots, WebSocket sessions, presence. Scale: owner placement across regions near editors, viewer fan-out tier, offline support, CRDT for offline-first clients.

Score yourself with the [rubric](README.md#scoring-rubric).
