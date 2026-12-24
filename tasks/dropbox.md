## System Design Task: File Storage and Sync (Dropbox)

### Problem Statement

Design a file storage and sync service like Dropbox or Google Drive. Users upload files of any
size, edit them on several devices, and see changes appear on their other devices within seconds.
They can share folders and restore old versions.

The question tests **large files (blobs)**: getting gigabytes from a phone or laptop into storage
without routing them through your app servers, resuming after a dropped connection, and syncing
only what changed.

---

### Functional Requirements

1. Upload and download files up to 50 GB.
2. Files in a synced folder appear on the user's other devices within about 10 seconds.
3. Editing a large file re-uploads only the changed parts.
4. Share a file or folder with other users (view or edit) or by link.
5. Keep 30 days of version history; restore deleted files.
6. Work offline; sync when back online, with a clear result when two devices edited the same file.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Users | 200M registered, 50M daily active |
| Data stored | ~5 GB per user on average, so around an exabyte before deduplication |
| Uploads | ~100M file changes/day, most under 1 MB, a long tail of multi-GB files |
| Durability | 11 nines for stored file contents |
| Sync latency | A change visible on other online devices within 10 s |
| Metadata consistency | A device never sees a folder in a state that never existed (no half-applied moves) |

### Out of Scope

Real-time co-editing inside documents, full-text search of contents, desktop client UI.

---

### What You Should Deliver

1. Requirements, numbers, API.
2. Data model: how files, blocks, versions and the folder tree are stored.
3. High-level architecture separating metadata from file contents.
4. Deep dives:
   - Upload path: presigned URLs, chunking, resumable and parallel upload
   - Delta sync and deduplication with content-addressed blocks
   - How devices learn about changes (notification + change cursor)
   - Conflicts and offline edits
5. Failure handling, security (sharing links, encryption), and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/dropbox-design.md) · [Caching and CDN](../distributed-systems/08-caching-strategies-and-patterns.md) · [Replication and consistency](../distributed-systems/04-replication-and-consistency.md) · [Sharding](../distributed-systems/10-sharding-and-consistent-hashing.md) · [Idempotency](../distributed-systems/06-distributed-transactions-sagas-outbox-idempotency.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. The upload of a 20 GB video dies at 70%. *(Upload in 4 MB blocks, each its own retried `PUT`; on resume the client asks which block hashes the server already has, uploaded-but-uncommitted ones included, and sends only the rest; the final commit re-checks every block.)*
2. A user inserts one byte at the start of a 2 GB file. With fixed 4 MB blocks, every block changes. *(Content-defined chunking with a rolling hash, so block boundaries move with the content.)*
3. Two laptops edit the same file offline and reconnect. *(Version vectors or base-revision checks; keep both and create a "conflicted copy" rather than silently overwrite.)*
4. A folder shared with 10,000 people is renamed. *(Folders are rows keyed by parent and name, so rename is a change on one row; clients learn through their change cursor, no file contents move.)*
5. Legal asks for a user's data to be deleted, but their blocks are deduplicated. *(Dedup only within the encryption-key scope (user, org or shared folder), so deleting a user-scope key makes their blocks unreadable; in an org scope, delete their files and let GC remove blocks no one else uses; global dedup would need convergent encryption, and deletion would only decrement ref counts.)*

**Must answer (security, privacy, operations):**

- How a share link is scoped and revoked
- Why app servers never stream file contents
- How you would detect and stop malware or illegal content being shared publicly

**Phase it (MVP → Growth → Scale):** MVP: whole-file upload via presigned URL, Postgres metadata, polling for changes. Growth: chunking with content hashes, dedup, per-block resumable uploads, long-poll change notifications. Scale: content-defined chunking, sharded metadata by namespace, tiered storage for cold blocks, per-region block stores.

Score yourself with the [rubric](README.md#scoring-rubric).
