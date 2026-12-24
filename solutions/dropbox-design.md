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
| File size spread | Median under 1 MB, tail up to 50 GB | Small files need low per-request overhead; large ones need resumable, parallel upload in blocks. |
| Sync target | 10 s | Devices need a push signal, not polling every few seconds. |

The split to state early: **metadata** (names, tree, versions, which blocks make a file) is small,
structured and needs strong consistency; **blocks** (file contents) are huge, immutable and need
durability and cheap storage. They get different systems.

---

## 2. API

```text
POST /uploads/check        {blocks: [sha256, ...]}                → which hashes are missing in the caller's dedup scope
POST /uploads/blocks       {sha256, size}                         → presigned PUT URL, signed with x-amz-checksum-sha256
POST /files/commit         {namespace_id, parent_id, name, node_id?, base_rev | null, block_list: [sha256...], size, mtime}
                           Idempotency-Key                        → {rev} | 409 {current_rev} (conflict)
GET  /files/{node_id}/blocks?rev=                                 → block list + presigned GET URLs
GET  /changes?namespace_id=&cursor=                               → {entries: [...], cursor, has_more} | 410 cursor expired
GET  /changes/longpoll?cursor=&timeout=60                         → returns early when there is news
POST /shares               {node_id, grantees, role} | {node_id, link: {expires_at, password?}}
```

Clients upload blocks straight to object storage with presigned URLs. App servers only handle
small JSON.

---

## 3. Data model

```text
namespaces        (namespace_id PK, owner_id, type: user | shared_folder, dedup_scope)
nodes             (namespace_id, node_id) PK, parent_id, name, type: file | folder, latest_rev, is_deleted
                  UNIQUE (namespace_id, parent_id, lower(name)) WHERE NOT is_deleted   ← the folder tree
file_revisions    (namespace_id, node_id, rev) PK, block_list[], size, created_by_device, created_at
journal           (namespace_id, seq) PK, node_id, rev, op: add | modify | move | delete     ← change log
blocks            (dedup_scope, sha256) PK, size, generation, regions, ref_count, zero_since, state: live | deleting
shares            (namespace_id, grantee_id, role)
device_cursors    (device_id, namespace_id) → last_seen_seq
```

- **Namespace** is the unit of sharding and consistency: a user's own files, or one shared folder.
  All metadata of one namespace lives on one shard, so a move inside it is one transaction.
- **Tree:** files and folders are rows that point to their `parent_id`; paths are computed, not
  stored. Every namespace has a real root folder row, so `parent_id` is never NULL (a NULL parent
  would let the unique index accept two top-level items with one name), and names are compared by
  `lower(name)` because paths are case-insensitive on most desktops. Renaming or moving a folder
  updates one row and writes one journal entry, however many files are under it.
- **Journal** is an append-only, per-namespace sequence of changes. It is how devices sync.
- **Blocks** are content-addressed: the key is the SHA-256 of the content, so identical content is
  stored once per **dedup scope**, which is the user or organization whose key encrypts it.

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
2. `POST /uploads/check` with the hash list; the server replies with the hashes missing in the
   user's dedup scope. Unchanged blocks and blocks already stored in that scope are skipped. A block
   with `ref_count` 0 (uploaded but not yet committed, or no longer used) counts as present while
   its `zero_since` is younger than about half the GC grace period, so a resumed upload does not
   resend it; older ones count as missing, since GC may be about to delete them. The commit
   re-verifies every block, so if one was deleted in between, the commit fails and the client
   re-uploads it.
3. For each missing block, the client gets a **presigned URL** and uploads directly to object
   storage, several blocks in parallel. A presigned URL is a short-lived, signed permission to
   `PUT` exactly one object key, so the app server never handles the bytes. The URL is signed with
   `x-amz-checksum-sha256` set to the block's hash, so storage rejects bytes that do not match the
   key; nobody can upload poisoned content under someone else's hash. The `blocks` row is inserted
   (with `ref_count` 0 and `zero_since` = now) only when storage's object-created event arrives,
   never at presign time, so a presign that is never used leaves no row claiming the block exists.
4. Resumability comes from the blocks: each block (at most 8 MB) is one `PUT`, retried alone on failure,
   and after a crash `/uploads/check` says which blocks are already stored, uncommitted ones
   included (step 2). A dropped connection loses only the blocks in flight. S3 multipart (parts ≥ 5 MiB, at most 10,000) is needed only for
   one object over the 5 GB single-`PUT` limit, as in the MVP's whole-file upload; multipart across a
   whole file makes one object and loses block dedup.
5. `POST /files/commit` records the new revision with its block list. This is the moment the
   change exists. In one transaction the server checks that every block exists in the user's scope
   and increments its `ref_count`, so a client cannot commit a file pointing at missing data.
   Knowing a hash must never be enough to claim a block (Dropbox's 2011 "Dropship" hack used this
   to download other people's files): blocks are keyed per scope, and for a block the user did not
   upload and cannot already read, the server challenges the client for the hash of random byte
   ranges before committing.

Commit is idempotent (Idempotency-Key), so a retry after a timeout cannot create two revisions.

### 5.2 Chunking and dedup

- **Fixed-size blocks (4 MB)** are simple and fine for most files. Their weakness: inserting
  bytes near the start shifts every boundary, so every block hash changes.
- **Content-defined chunking** places boundaries where a rolling hash of the last ~48 bytes hits a
  pattern, giving variable blocks (for example 1-8 MB, average 4 MB). An insertion changes only the
  blocks around it. Choose it when large files are edited in place (VM images, design files).
- **Dedup scope = encryption-key scope** (a user or an organization). Global dedup would save more
  on popular files, but it lets a user test whether a file exists anywhere ("do you already have
  this hash?"), and it needs convergent encryption (key derived from the content), so deleting a
  user only decrements ref counts instead of making their data unreadable. State the trade-off.

### 5.3 Sync: how devices learn about changes

- Every metadata change appends to the namespace's **journal** with the next sequence number,
  in the same transaction as the file change.
- Each device keeps a **cursor** per namespace. `GET /changes?cursor=` returns entries after it.
- To get the 10 s target without hammering the API, clients hold a **long poll** (or a WebSocket)
  on the notification service, which returns as soon as any namespace they follow changes. The
  notification only says "something changed"; the client then pulls `/changes`. This keeps the
  notification path tiny and stateless, and the journal remains the single source of truth.
- Shared folder with 10,000 members renamed: one row update, one journal entry; 10,000
  notifications (cheap), each client pulls the same entry. No file contents move.
- The journal is kept for a bounded window (for example 30 days). A device offline longer gets
  `410 cursor expired` and does a full resync: list the tree, compare block hashes, transfer the
  differences.

### 5.4 Conflicts and offline edits

- Every commit carries `base_rev`, the revision the client started from. The check is one atomic
  `UPDATE nodes SET latest_rev = :new WHERE namespace_id = :ns AND node_id = :id AND latest_rev =
  :base_rev`; zero rows updated means `409`.
- A new file (`base_rev = null`) gets `409` if `(parent_id, lower(name))` already exists, via the unique
  constraint. Two devices that create the same path offline end in a conflicted copy, not two
  entries with one name.
- The client then keeps both: it commits its version as `report (Alice's conflicted copy).docx`.
  Silent last-writer-wins loses work, which users hate more than a duplicate file.
- Moves and deletes in a namespace are serialized by the shard; cross-namespace moves (between a
  user's files and a shared folder) are copy + delete with a small saga.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Upload interrupted | Client resumes; `/uploads/check` tells it which blocks are already stored, including uploaded but uncommitted ones, so only the rest are resent |
| Client commits but crashes before seeing the response | Retry with the same Idempotency-Key returns the same rev |
| Metadata shard primary fails | Synchronous replica promoted; clients retry commits; reads of other namespaces unaffected |
| Notification service down | Clients fall back to polling `/changes` every minute; nothing is lost |
| Orphan blocks (uploaded, never committed) | GC takes blocks whose ref_count has been 0 for a grace period (a day), marks the row deleting, rechecks ref_count and deletes only if still 0. Commit increments refs in the same transaction that verifies blocks (a deleting or missing block fails the commit, and the client re-uploads it), and `/uploads/check` treats ref_count-0 blocks older than half the grace period as missing, so GC never deletes a block a commit relies on. A re-upload of a block being deleted must not land on the key GC is removing: object keys are `scope/sha256/generation` and each re-upload gets a new generation (or presigns for that hash are refused until the delete finishes) |
| Region loss | Erasure coding across zones does not survive a region loss, so a block is copied to a second region before its commit is acknowledged (or the commit records which regions hold it). Metadata is replicated asynchronously to a standby region (RPO of seconds) and never references a block the standby lacks |

---

## 7. Security and abuse

- Encryption at rest with per-user (or per-organization) data keys wrapped by a KMS master key.
  Because dedup never crosses that scope, deleting the key makes all of that scope's blocks
  unreadable, backups included (crypto-shredding). That works for a user scope or a whole
  organization leaving; one member of an organization scope cannot be erased by deleting the key,
  so their files are deleted, their refs decremented, and GC removes the blocks no one else uses
  (backups expire on their own schedule).
- Presigned URLs are short-lived (minutes) and scoped to one object; share links are random
  tokens with optional expiry and password, revocable by deleting the token row.
- Access checks happen on metadata reads; a block URL is only issued after the check.
- Malware and illegal content scanning on files that are shared publicly; rate limits on public
  link downloads to stop the service from being used as free hosting.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Whole-file presigned upload (multipart above 5 GB), Postgres metadata with a journal, clients poll | Large-file uploads fail or re-upload too much |
| Growth | 4 MB blocks with hashes, dedup, per-block resumable uploads, long-poll notifications | Metadata DB hot; storage bill dominated by cold data |
| Scale | Metadata sharded by namespace, content-defined chunking for big editable files, cold storage tiers, multi-region block placement | |

What not to build yet: your own block storage system. Object storage gives the durability for a
fraction of the effort until the storage bill justifies a custom tier.

---

## 9. What changes by level

- **Mid:** separates metadata from contents, uses presigned URLs, explains chunking.
- **Senior:** dedup with content hashes, journal + cursor sync, long-poll notifications,
  conflicts with base revisions, idempotent commits.
- **Staff:** namespace as the sharding and consistency unit, content-defined chunking when it pays
  off, dedup scope vs privacy and deletion, proof of possession, storage tiering and cost.

---

## 10. Trade-offs at a glance

| Decision | Chosen | Given up | Flips when |
|---|---|---|---|
| Bytes path | Presigned direct-to-storage | Server-side inspection during upload | Compliance requires inline scanning |
| Blocks | Fixed 4 MB, content-defined for big editable files | Simplicity | Mostly small, write-once files |
| Dedup scope | Per user or org | Global savings | Public, non-sensitive content |
| Sync signal | Long-poll + journal pull | Pure push of changes | Very few devices per user |
| Conflicts | Conflicted copy | Automatic merge | Format supports merging (text, CRDT docs) |
