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
POST /uploads/check        {namespace_id, blocks: [sha256, ...]}  → which hashes are missing in that namespace's dedup scope
POST /uploads/blocks       {namespace_id, sha256, size}           → presigned PUT URL, signed with x-amz-checksum-sha256
POST /files/commit         {namespace_id, parent_id, name, node_id?, base_rev | null, block_list: [sha256...], size, mtime}
                           Idempotency-Key                        → {rev} | 409 {current_rev} (conflict)
POST /files/move           {namespace_id, node_id, new_parent_id, new_name}   → ok | 409 (name taken, or a cycle)
POST /files/delete | /files/restore   {namespace_id, node_id, rev?}           → ok | 409 (name taken)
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
nodes             (namespace_id, node_id) PK, parent_id, name, type: file | folder | mount, latest_rev, is_deleted
                  (a mount places a shared folder's namespace in a member's tree)
                  UNIQUE (namespace_id, parent_id, lower(name)) WHERE NOT is_deleted   ← the folder tree
file_revisions    (namespace_id, node_id, rev) PK, block_list[], size, created_by_device, created_at
journal           (namespace_id, seq) PK, node_id, rev, op: add | modify | move | delete     ← change log
blocks            (dedup_scope, sha256) PK, size, generation, regions, ref_count, zero_since, last_ref_at, state: live | deleting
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
  stored once per **dedup scope**, which is the user, organization or shared folder whose key
  encrypts it. Each namespace records its scope, and uploads and commits use the scope of the
  namespace being written. A shared folder outside an organization is its own scope: if it used
  the owner's scope, a member could probe the owner's private files with `/uploads/check`, and
  deleting the owner's key would destroy the members' copy.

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
   target namespace's dedup scope. Unchanged blocks and blocks already stored in that scope are
   skipped. A block with `ref_count` 0 (uploaded but not yet committed, or no longer used) counts as
   present while its `zero_since` is younger than about half the GC grace period, so a resumed
   upload does not resend it; older ones count as missing, since GC may be about to delete them.
   Each check also resets `zero_since` on the live ref-0 blocks it reports present, and a long
   upload re-runs it every few hours, so a multi-day upload on a slow link does not watch its first
   blocks expire before it commits. The commit re-verifies every block, so if one was deleted in
   between, the commit fails and the client re-uploads it.
3. For each missing block, the client gets a **presigned URL** and uploads directly to object
   storage, several blocks in parallel. A presigned URL is a short-lived, signed permission to
   `PUT` exactly one object key, so the app server never handles the bytes. The URL is signed with
   `x-amz-checksum-sha256` (the base64 of the block's SHA-256) as a signed header, so the client
   must send it unchanged and storage rejects bytes that do not match (`BadDigest`); nobody can
   upload poisoned content under someone else's hash. The `blocks` row is inserted (with
   `ref_count` 0 and `zero_since` = now) only when storage's object-created event arrives, never
   at presign time, so a presign that is never used leaves no row claiming the block exists.
4. Resumability comes from the blocks: each block (at most 8 MB) is one `PUT`, retried alone on failure,
   and after a crash `/uploads/check` says which blocks are already stored, uncommitted ones
   included (step 2). A dropped connection loses only the blocks in flight. S3 multipart (parts ≥ 5 MiB, at most 10,000) is needed only for
   one object over the 5 GB single-`PUT` limit, as in the MVP's whole-file upload; multipart across a
   whole file makes one object and loses block dedup.
5. `POST /files/commit` records the new revision with its block list. This is the moment the
   change exists. The `blocks` rows are keyed by scope, which can span many namespace shards, so
   this is two steps, in this order: first, in one transaction on the block rows, the server checks
   that every block exists and is live in the namespace's scope and increments its `ref_count`;
   then it writes the revision on the namespace's shard. If that write fails (`409`), it decrements
   them again. A crash between the steps leaves a count too high, which only delays GC until a
   periodic recount against `file_revisions` fixes it (skipping blocks whose `last_ref_at` is
   within the last hour, so it cannot race a commit in flight); the reverse order could let GC
   delete a block a revision already uses. A client cannot commit a file pointing at missing data.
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
- **Dedup scope = encryption-key scope** (a user, an organization or a shared folder). Global dedup
  would save more on popular files, but it lets a user test whether a file exists anywhere ("do you
  already have this hash?"), and it needs convergent encryption (key derived from the content), so
  deleting a user only decrements ref counts instead of making their data unreadable. State the
  trade-off. The same probe works between colleagues inside one organization scope; the organization
  owns that data, but if members must not learn of each other's files, `/uploads/check` reports a
  block as present only when the caller can already read a file that uses it.

### 5.3 Sync: how devices learn about changes

- Every metadata change appends to the namespace's **journal** with the next sequence number,
  in the same transaction as the file change. The next number is a counter on the namespace row,
  so writes to one namespace are serialized by that row lock and commit in `seq` order; a reader
  never skips an entry that commits late with a lower number.
- Each device keeps a **cursor** per namespace. `GET /changes?cursor=` returns entries after it.
- To get the 10 s target without hammering the API, clients hold a **long poll** (or a WebSocket)
  on the notification service, which returns as soon as any namespace they follow changes. The
  notification only says "something changed"; the client then pulls `/changes`. This keeps the
  notification path tiny and stateless, and the journal remains the single source of truth.
- Shared folder with 10,000 members renamed: one row update, one journal entry; 10,000
  notifications (cheap), each client pulls the same entry. No file contents move.
- The journal is kept for a bounded window (for example 30 days). A device offline longer gets
  `410 cursor expired` and does a full resync: list the tree, compare block hashes, transfer the
  differences. Files it edited offline still commit with their old `base_rev`, so a file
  changed on both sides becomes a conflicted copy instead of one side silently winning.

### 5.4 Conflicts and offline edits

- Every commit carries `base_rev`, the revision the client started from. The check is one atomic
  `UPDATE nodes SET latest_rev = :new WHERE namespace_id = :ns AND node_id = :id AND latest_rev =
  :base_rev AND NOT is_deleted`; zero rows updated means `409`. A commit to an existing file
  changes only its contents, never its parent or name, so an offline edit does not undo a rename
  made elsewhere. The `UPDATE` sees only the file's own row, so in the same transaction (under
  the namespace lock) the commit also walks up from the parent and gets `409` if any folder above
  is deleted; a new file or a move into a deleted folder is refused the same way. After that `409`
  the client commits its version as a new file at the old path (re-creating the folders), so
  the edit does not vanish into the trash.
- A new file (`base_rev = null`) gets `409` if `(parent_id, lower(name))` already exists, via the unique
  constraint. Two devices that create the same path offline end in a conflicted copy, not two
  entries with one name.
- The client then keeps both: it commits its version as `report (Alice's conflicted copy).docx`.
  Silent last-writer-wins loses work, which users hate more than a duplicate file.
- Moves and deletes in a namespace are serialized by the namespace row lock (5.3). A move walks up
  from the new parent and returns `409` if it reaches the folder being moved: moving a folder into
  its own descendant would make a cycle and cut the subtree off from the root. Because of the lock,
  two concurrent moves (A into B, B into A) cannot each pass the check. A mount is never moved
  into the shared folder it points to.
- Deleting a folder marks one row; its subtree is hidden with it. After 30 days a background job
  marks the whole subtree deleted as of the folder's delete time, so its files stop counting as
  current and release their blocks; otherwise a deleted folder would pin its contents forever. A
  revision keeps its block refs until it is more than 30 days old and no longer current (a
  deleted file's last revision counts as current for 30 days after the delete), so a restore
  within that window always finds its blocks. Restoring a file whose folder was deleted
  re-creates the path with new folder rows and moves the file there; un-deleting the old folder
  row would bring back every file deleted with it. A restore takes a conflicted-copy name if the
  old name is taken.
- Cross-namespace moves (between a user's files and a shared folder, or sharing an existing
  folder) are copy + delete with a small saga; when the two dedup scopes differ, the blocks are
  copied server-side into the target scope, since each scope has its own key.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Upload interrupted | Client resumes; `/uploads/check` tells it which blocks are already stored, including uploaded but uncommitted ones, so only the rest are resent |
| Client commits but crashes before seeing the response | Retry with the same Idempotency-Key returns the same rev |
| Metadata shard primary fails | Synchronous replica promoted; clients retry commits; reads of other namespaces unaffected |
| Notification service down | Clients fall back to polling `/changes` every minute; nothing is lost |
| Orphan blocks (uploaded, never committed) | GC takes blocks whose ref_count has been 0 for a grace period (a day), marks the row deleting, rechecks ref_count and deletes only if still 0. Commit increments refs in the same transaction that verifies blocks (a deleting or missing block fails the commit, and the client re-uploads it), and `/uploads/check` treats ref_count-0 blocks older than half the grace period as missing, so GC never deletes a block a commit relies on. A re-upload of a block being deleted must not land on the key GC is removing: object keys are `scope/sha256/generation` and each re-upload gets a new generation (or presigns for that hash are refused until the delete finishes) |
| Region loss | Erasure coding across zones does not survive a region loss, so a block is copied to a second region before its commit is acknowledged (or the commit records which regions hold it). Metadata is replicated asynchronously to a standby region (RPO of seconds) and never references a block the standby lacks. The standby starts a new journal epoch on promotion: cursors from before it get `410`, because the lost seconds' sequence numbers will be reused for different changes, and the full resync re-commits any edit whose acknowledged commit was lost. Revision numbers carry the epoch in their high bits for the same reason: a device holding a lost rev gets `409` and keeps a conflicted copy, instead of matching a new revision with the same number. The blocks shards and namespace shards lag by different amounts, so the standby can hold a revision whose `ref_count` increment was lost; GC stays paused after promotion until a full recount against `file_revisions` has run |

---

## 7. Security and abuse

- Encryption at rest with a data key per dedup scope (user, organization or shared folder), wrapped
  by a KMS master key. Because dedup never crosses that scope, deleting the key makes all of that
  scope's blocks unreadable, backups included (crypto-shredding). That works for a user scope or a
  whole organization leaving; one member of an organization scope cannot be erased by deleting the
  key, so their files are deleted, their refs decremented, and GC removes the blocks no one else
  uses (backups expire on their own schedule).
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
| Dedup scope | Per user, org or shared folder | Global savings | Public, non-sensitive content |
| Sync signal | Long-poll + journal pull | Pure push of changes | Very few devices per user |
| Conflicts | Conflicted copy | Automatic merge | Format supports merging (text, CRDT docs) |
