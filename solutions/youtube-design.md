# Video Upload and Streaming (YouTube): Design Document

An interview-length design for the [video platform task](../tasks/youtube.md). The pattern is
**large blobs end to end**. Two flows matter: getting a huge file in and processed, and getting
small video segments out to a billion viewers cheaply.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Upload rate | 500 h/min = 720K hours/day | Processing is a large batch fleet; must parallelize within a video. |
| Stored per hour of video | Original ~2-10 GB + renditions ~5-15 GB (full ladder to 4K, H.264 plus VP9/AV1 copies; only ~3-5 GB if H.264 up to 1080p) | (7-25 GB) × 720K h ≈ 5-18 PB/day before tiering: object storage with cold tiers; storage cost is a first-class requirement. |
| Watch time | 1B h/day; average delivered bitrate ~2 Mbps | 1B × 3,600 s × 2 Mb/s = 7.2 × 10¹⁸ bits ≈ **0.9 EB/day ≈ 83 Tbps average egress**, several times that at peak. Only a CDN with edge caches can carry this; origin must see a tiny fraction. |
| Start-up | < 2 s | First segments small and cached at the edge; manifest fetched fast. |

The arithmetic on egress is the point to say: bandwidth is the biggest cost, so caching
efficiency and codec choice are cost decisions, not just quality ones.

---

## 2. API

```text
POST /videos                         {title, description, visibility} → {video_id, upload_url (resumable session)}
PUT  {upload_url}                    Content-Range chunks → 308 + Range: bytes=0-{last durably stored} until complete
PUT  {upload_url}  (empty body)      Content-Range: bytes */{total} → 308 + Range header = bytes durably stored so far
GET  /videos/{id}                    metadata + status: processing | ready | failed
GET  /videos/{id}/manifest.m3u8      HLS master playlist (or DASH .mpd) + segment token, after a visibility check
GET  <cdn>/v/{id}/{rendition}/{encode_version}/{segment}.m4s   media segments
POST /videos/{id}/views              view beacon from the player (batched)
```

---

## 3. Data model

```text
videos       (video_id PK, owner_id, title, description, visibility, status, duration, created_at)
renditions   (video_id, rendition) PK, codec, resolution, bitrate, encode_version, manifest_path, status
jobs         (job_id PK, video_id, stage, chunk_index?, status, attempts, worker, lease_until)
originals    object storage: originals/{video_id}             (never deleted while the video exists)
segments     object storage: v/{video_id}/{rendition}/{encode_version}/{n}.m4s + playlists
             (a re-encode writes a new encode_version, so a path never changes content; the old
             version is deleted only after the longest token lifetime, so players mid-playback finish)
view_counts  (video_id) → count, updated by a stream job
```

---

## 4. High-level design

```text
 Creator ─resumable upload─▶ Object storage (originals)
                                   │ upload complete event
                                   ▼
                        ┌─────────────────────┐   ┌──────────────────────────────────────┐
                        │ Processing          │──▶│ Workers (sandboxed):                 │
                        │ orchestrator (DAG)  │   │ inspect → split → encode chunks ×N   │
                        └─────────────────────┘   │ → stitch/package (HLS/DASH) → thumbs │
                                   │              │ → copyright match → safety checks    │
                                   │              └──────────────────┬───────────────────┘
                                   ▼                                 ▼
                        Metadata DB (status=ready)        Object storage (segments + manifests)
                                                                     │ origin
 Viewer ─▶ API (metadata, signed manifest) ─▶ Player ─▶ CDN edge ◀───┘  (ISP-embedded caches at scale)
 Player ──view beacons──▶ Kafka ──▶ view counter job ──▶ view_counts
```

---

## 5. Deep dives

### 5.1 Resumable upload

- `POST /videos` creates a **resumable upload session** (an upload URL bound to the video id).
  The client sends chunks of a few MB with `Content-Range`; after a failure it sends an empty `PUT`
  with `Content-Range: bytes */{total}`, gets `308` with a `Range` header saying what the server
  has (tus does the same with `HEAD` and `Upload-Offset`), and continues from there.
- Behind the session, S3 multipart upload stores the file. It allows at most 10,000 parts, so a
  256 GB file needs parts of at least 256 GB / 10,000 ≈ 26 MB: the session tells the client to send
  chunks that are a multiple of 32 MB (only the last may be shorter), and each chunk is stored as
  whole parts. The `Range` in each `308` covers only bytes in parts that storage has completed, so
  a crash of the upload service loses nothing it reported; the client always continues from the
  reported `Range`, even if that is behind what it sent. (Smaller chunks would sit in a buffer the
  `Range` never covers, and a client that rewinds to the `Range` would resend them forever.)
- Bytes go through a thin upload service straight to storage; API servers handle only metadata.
- On completion, storage emits an event that starts processing.

### 5.2 Transcoding pipeline

- **Inspect** the original (codec, resolution, duration, corruption).
- **Split** it into chunks whose length is a multiple of the segment duration (for example 4
  segments of 4 s), so chunk edges fall on segment boundaries. Source keyframes rarely land
  exactly there, so each worker starts decoding at the source keyframe before its chunk start and
  drops the frames before the boundary; each chunk then encodes independently and starts with an
  IDR frame.
- **Encode** chunks in parallel across many workers into a **bitrate ladder**, for example 144p,
  240p, 360p, 480p, 720p, 1080p, 1440p, 4K, each at a target bitrate. A 2-hour video is 450
  chunks of 16 s; across 8 renditions that is 3,600 parallel jobs, which finish in minutes instead
  of hours.
- **Align keyframes:** every rendition uses the same fixed GOP, with an IDR frame at each segment
  boundary, so segment n starts at the same time in every rendition and the player can switch
  between them. Audio is encoded once, as one stream for the whole video, not per chunk: chunked
  AAC leaves encoder-priming gaps (audible clicks) at chunk joins.
- **Codecs:** H.264 for compatibility everywhere; at the same quality VP9 needs roughly 30-40% less
  bitrate and AV1 roughly 50% less than H.264, but both cost much more CPU to encode. Spend that CPU
  only on videos with enough views to pay it back (encode AV1 later, once a video is popular).
- **Package** into HLS and/or DASH: fixed-length segments (2-6 s) per rendition plus playlists.
  CMAF lets one set of fMP4 segments serve both; with DRM, only if both use the same encryption
  scheme (`cbcs` common encryption, which FairPlay, Widevine and PlayReady all accept).
- **Publish fast:** make low renditions available first so short videos are watchable in
  minutes; higher renditions appear as they finish.
- The orchestrator is a DAG engine with leased jobs and retries (see the
  [job scheduler](job-scheduler-postgres-deep-dive.md) and
  [DAG orchestration](dag-pipeline-orchestration-design.md) designs). Segments are written
  create-only (`If-None-Match: *`), so a worker that lost its lease but still runs cannot overwrite
  a segment that is already written and maybe cached; a `412` counts as written. Encoding workers
  run in sandboxes because decoders parse untrusted files.

### 5.3 Adaptive bitrate streaming and the CDN

- The player downloads the master playlist, picks a starting rendition from measured bandwidth,
  then fetches segments one by one, switching up or down between segments as throughput changes.
  That is **adaptive bitrate (ABR)**; it is why rebuffering stays low on bad networks.
- Segments are immutable, so they cache perfectly: long TTLs, and paths that include an
  `encode_version` so a re-encode never reuses a cached path.
- **Popularity is skewed:** a small set of videos makes up most views. The CDN hierarchy
  (edge → regional → origin shield → origin) keeps the origin hit rate tiny. At the largest scale,
  caches placed inside ISP networks serve the head of the popularity curve.
- **Pre-warming:** for a big creator's release, push the first segments of the popular renditions
  to edges before publish. **Request coalescing** at the edge makes 10,000 simultaneous misses for
  one segment turn into one origin fetch.
- Every segment request carries a **token for the video's path prefix** (or a signed cookie),
  public videos included, checked at the edge on hits and misses alike and left out of the cache
  key, so one cached copy serves every authorized viewer. The API issues a token (valid a few
  hours) only after checking visibility, with the manifest; the player fetches a fresh token before
  expiry and keeps the playlists it started with, so a two-hour playback does not break, even
  across a re-encode. Per-segment URLs with short expiry would break long playback and, if the
  token were in the cache key, make every viewer a cache miss. Without a token on public segments, the edge could not tell a video that just turned private from a public
  one, and a cache miss would refetch it from origin for anyone holding an old manifest.
- When a video turns private, is taken down, gets a copyright block or is deleted, the API stops
  issuing tokens for it and pushes `(video_id, changed_at)` to a revocation list at every edge,
  which rejects tokens issued before that time (entries expire after the token lifetime, so the
  list stays small). Then purge its path prefix from the CDN so the cached bytes go too.

### 5.4 View counts

Player beacons go to Kafka; a stream job validates views (the beacon must name a playback
session the API issued with a token, minimum watch time, bot filters), deduplicates per session,
and updates counts with batched increments, the same pattern as the
[distributed counter](distributed-counter-design.md). Displayed counts can lag a little; large
sudden jumps are held for fraud review.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Upload interrupted | Resume from the last confirmed byte |
| Encoding worker dies | Its chunk lease expires; another worker re-encodes that chunk only |
| Corrupt or malicious file | Inspect stage rejects it; sandbox contains decoder exploits |
| CDN edge outage | DNS/anycast shifts users to the next edge; the player retries segments from alternate CDN hosts listed in the manifest |
| Origin overload on a viral video | Origin shield and request coalescing; pre-warm when predictable |
| Storage region loss | Originals replicated across regions; renditions can be regenerated from originals |

---

## 7. Copyright, safety and privacy

- Fingerprint audio and video on upload and match against a reference database; block, monetize
  for the owner, or track per the rights holder's policy.
- Safety classifiers on frames and audio before or shortly after publish; human review queues.
- Private videos: path-prefix tokens or signed cookies on every segment, checked at the edge; on
  any change that stops a viewer, a revocation list entry plus a CDN purge; no public listing,
  owner-only metadata.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Upload to object storage, one encoding job per video into 3 H.264 renditions, HLS via a CDN | Long videos take hours to process |
| Growth | Resumable uploads, chunked parallel encoding, full ladder, view counter stream, path-prefix tokens or signed cookies on segments | Storage and egress bills dominate |
| Scale | Per-title encoding, AV1/VP9 for popular videos, cold-tier originals, CDN pre-warming, ISP caches | |

---

## 9. What changes by level

- **Mid:** object storage + CDN, a transcoding queue, multiple resolutions.
- **Senior:** resumable uploads, chunked parallel encoding, ABR with HLS/DASH, immutable segments,
  path-prefix tokens or signed cookies, async view counts.
- **Staff:** egress arithmetic driving codec and caching choices, popularity-aware encoding,
  storage tiering, pre-warming and coalescing, live streaming differences.
