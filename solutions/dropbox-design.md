# File Storage and Sync (Dropbox): Design Document

An interview-length design for the [file sync task](../tasks/dropbox.md). The pattern under test
is **handling large blobs**: keep bytes out of your app servers, upload in resumable pieces,
store each piece once, and sync metadata separately from contents.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Stored data | ~1 EB logical | Contents go to object storage, never a database. Dedup and cold tiers matter for cost. |
| File changes | 100M/day ≈ 1.2K/s average, a few K/s peak | The metadata write rate is modest. One well-designed metadata store, sharded by namespace, handles it. |
| File size spread | Median under 1 MB, tail up to 50 GB | Small files need low per-request overhead; large ones need multipart, resumable, parallel upload. |
| Sync target | 10 s | Devices need a push signal, not polling every few seconds. |

The split to state early: **metadata** (names, tree, versions, which blocks make a file) is small,
structured and needs strong consistency; **blocks** (file contents) are huge, immutable and need
durability and cheap storage. They get different systems.

---

## 2. API

```text
POST /uploads/check        {blocks: [sha256, ...]}                → which hashes the server is missing
POST /uploads/blocks       {sha256}                               → presigned PUT URL (or multipart init for big blocks)
POST /files/commit         {namespace_id, path, base_rev, block_list: [sha256...], size, mtime}
                           Idempotency-Key                        → {rev} | 409 {current_rev} (conflict)
GET  /files/{file_id}/blocks?rev=                                 → block list + presigned GET URLs
GET  /changes?namespace_id=&cursor=                               → {entries: [...], cursor, has_more}
GET  /changes/longpoll?cursor=&timeout=60                         → returns early when there is news
POST /shares               {path, grantees, role} | {path, link: {expires_at, password?}}
```

Clients upload blocks straight to object storage with presigned URLs. App servers only handle
small JSON.

---

## 3. Data model

```text
namespaces        (namespace_id PK, owner_id, type: user | shared_folder)
files             (namespace_id, file_id) PK, path, latest_rev, is_deleted
file_revisions    (namespace_id, file_id, rev) PK, block_list[], size, created_by_device, created_at
journal           (namespace_id, seq) PK, file_id, rev, op: add | modify | move | delete     ← change log
blocks            (sha256 PK, size, storage_location, ref_count)
shares            (namespace_id, grantee_id, role)
device_cursors    (device_id, namespace_id) → last_seen_seq
```

- **Namespace** is the unit of sharding and consistency: a user's own files, or one shared folder.
  All metadata of one namespace lives on one shard, so a move inside it is one transaction.
- **Journal** is an append-only, per-namespace sequence of changes. It is how devices sync.
- **Blocks** are content-addressed: the key is the SHA-256 of the content, so identical content is
  stored once.

---

## 4. High-level design

```text
               small JSON                         presigned PUT/GET (bytes)
 Client ─────────────────▶ ┌──────────────┐     ┌───────────────────────────────┐
   │                       │ API / sync   │     │ Object storage (block store)  │
   │                       │ service      │     │ hot tier → cold tier by age   │
   │                       └──┬───────┬───┘     └──────────────┬────────────────┘
   │                          │       │                        │ CDN for popular shared links
   │                 metadata │       │ publish "namespace N changed"
   │                          ▼       ▼
   │              ┌─────────────────┐ ┌───────────────────┐
   │              │ Metadata store  │ │ Notification svc  │◀── long-poll / WebSocket from clients
   │              │ (sharded by     │ └───────────────────┘
   │              │  namespace)     │
   │              └─────────────────┘
   └──────────────── uploads/downloads go to object storage directly ─────────────────────▶
   Background: block GC (ref counts), malware scanning, thumbnailing, tiering
```

---

## 5. Deep dives

### 5.1 Upload path

1. The client splits the file into blocks and hashes each one.
2. `POST /uploads/check` with the hash list; the server replies with the hashes it does not have.
   Unchanged blocks and blocks someone else already uploaded are skipped (dedup).
3. For each missing block, the client gets a **presigned URL** and uploads directly to object
   storage, several blocks in parallel. A presigned URL is a short-lived, signed permission to
   `PUT` exactly one object key, so the app server never handles the bytes.
4. Very large blocks or whole-file uploads use **multipart upload**: parts upload independently,
   failed parts are retried alone, and a final "complete" call stitches them. A dropped connection
   loses at most one part.
5. `POST /files/commit` records the new revision with its block list. This is the moment the
   change exists. The server checks that every block in the list exists (storage `HEAD` or its own
   blocks table) before committing, so a client cannot commit a file pointing at missing data.

Commit is idempotent (Idempotency-Key), so a retry after a timeout cannot create two revisions.

### 5.2 Chunking and dedup

- **Fixed-size blocks (4 MB)** are simple and fine for most files. Their weakness: inserting
  bytes near the start shifts every boundary, so every block hash changes.
- **Content-defined chunking** places boundaries where a rolling hash of the last ~48 bytes hits a
  pattern, giving variable blocks (for example 1-8 MB, average 4 MB). An insertion changes only the
  blocks around it. Choose it when large files are edited in place (VM images, design files).
- Dedup works across users because block keys are content hashes. This saves a lot on popular
  files, but it lets a user test whether a given file exists on the service ("do you already
  have this hash?"). Mitigations: only dedup within a user or an organization, or always require
  upload of small blocks. State the trade-off.

### 5.3 Sync: how devices learn about changes

- Every metadata change appends to the namespace's **journal** with the next sequence number,
  in the same transaction as the file change.
- Each device keeps a **cursor** per namespace. `GET /changes?cursor=` returns entries after it.
- To get the 10 s target without hammering the API, clients hold a **long poll** (or a WebSocket)
  on the notification service, which returns as soon as any namespace they follow changes. The
  notification only says "something changed"; the client then pulls `/changes`. This keeps the
  notification path tiny and stateless, and the journal remains the single source of truth.
- Shared folder with 10,000 members: one journal entry; 10,000 notifications (cheap), each client
  pulls the same entry. No file contents move on a rename.

### 5.4 Conflicts and offline edits

- Every commit carries `base_rev`, the revision the client started from. If the file's
  `latest_rev` is still `base_rev`, the commit wins. If not, the server returns `409`.
- The client then keeps both: it commits its version as `report (Alice's conflicted copy).docx`.
  Silent last-writer-wins loses work, which users hate more than a duplicate file.
- Moves and deletes in a namespace are serialized by the shard; cross-namespace moves (between a
  user's files and a shared folder) are copy + delete with a small saga.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Upload interrupted | Client resumes; `uploads/check` and multipart part listing tell it what is already stored |
| Client commits but crashes before seeing the response | Retry with the same Idempotency-Key returns the same rev |
| Metadata shard primary fails | Synchronous replica promoted; clients retry commits; reads of other namespaces unaffected |
| Notification service down | Clients fall back to polling `/changes` every minute; nothing is lost |
| Orphan blocks (uploaded, never committed) | GC deletes blocks with ref_count 0 older than a day |
| Region loss | Blocks replicated across regions or erasure-coded across zones; metadata replicated asynchronously to a standby region (RPO of seconds) |

---

## 7. Security and abuse

- Encryption at rest with per-user (or per-organization) data keys wrapped by a KMS master key;
  deleting a user's key makes their blocks unreadable even if shared blocks remain.
- Presigned URLs are short-lived (minutes) and scoped to one object; share links are random
  tokens with optional expiry and password, revocable by deleting the token row.
- Access checks happen on metadata reads; a block URL is only issued after the check.
- Malware and illegal content scanning on files that are shared publicly; rate limits on public
  link downloads to stop the service from being used as free hosting.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Whole-file presigned upload, Postgres metadata with a journal, clients poll | Large-file uploads fail or re-upload too much |
| Growth | 4 MB blocks with hashes, dedup, multipart resumable uploads, long-poll notifications | Metadata DB hot; storage bill dominated by cold data |
| Scale | Metadata sharded by namespace, content-defined chunking for big editable files, cold storage tiers, multi-region block placement | |

What not to build yet: your own block storage system. Object storage gives the durability for a
fraction of the effort until the storage bill justifies a custom tier.

---

## 9. What changes by level

- **Mid:** separates metadata from contents, uses presigned URLs, explains chunking.
- **Senior:** dedup with content hashes, journal + cursor sync, long-poll notifications,
  conflicts with base revisions, idempotent commits.
- **Staff:** namespace as the sharding and consistency unit, content-defined chunking when it pays
  off, dedup privacy leak, deletion with shared blocks, storage tiering and cost.

---

## 10. Trade-offs at a glance

| Decision | Chosen | Given up | Flips when |
|---|---|---|---|
| Bytes path | Presigned direct-to-storage | Server-side inspection during upload | Compliance requires inline scanning |
| Blocks | Fixed 4 MB, content-defined for big editable files | Simplicity | Mostly small, write-once files |
| Dedup scope | Per user or org | Global savings | Public, non-sensitive content |
| Sync signal | Long-poll + journal pull | Pure push of changes | Very few devices per user |
| Conflicts | Conflicted copy | Automatic merge | Format supports merging (text, CRDT docs) |
