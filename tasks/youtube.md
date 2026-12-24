## System Design Task: Video Upload and Streaming (YouTube)

### Problem Statement

Design a video platform like YouTube: creators upload videos, the platform processes them into
formats every device can play, and viewers stream them with quick start and no buffering on
networks from fiber to weak mobile.

The question tests **large blobs end to end**: resumable uploads, a parallel transcoding pipeline,
adaptive bitrate streaming, and a CDN that carries almost all the bytes.

---

### Functional Requirements

1. Upload videos up to 12 hours / 256 GB, resumable.
2. The video becomes watchable within minutes of upload for short videos.
3. Stream on any device with adaptive quality (144p to 4K).
4. Show title, description, view counts; search and recommendations are out of scope.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Uploads | Assume 500 hours of video per minute |
| Watch time | 1B hours per day |
| Start-up time | Playback starts in under 2 s, p90 |
| Rebuffering | Under 1% of watch time |
| Durability | Uploaded originals are never lost |
| Cost | Bandwidth and storage dominate; design to minimize them |

### Out of Scope

Recommendations, live streaming (mention what changes), comments, monetization.

---

### What You Should Deliver

1. Requirements, the numbers that matter (storage per day, egress), API.
2. Data model for videos, renditions and processing jobs.
3. High-level design for upload, processing and playback.
4. Deep dives:
   - Resumable upload of very large files
   - The transcoding pipeline: splitting, parallel encoding, the bitrate ladder, codecs
   - Adaptive bitrate streaming (HLS/DASH) and the role of the CDN
   - View counts at scale
5. Failure handling, copyright and abuse, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/youtube-design.md) · [Dropbox](dropbox.md) (blob upload) · [Caching and CDN](../distributed-systems/08-caching-strategies-and-patterns.md) · [DAG orchestration](dag-pipeline-orchestration.md) · [Distributed counter](distributed-counter.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. A creator with 50M subscribers publishes; 2M people press play in the first minute. *(Pre-warm the CDN with the first segments of the popular renditions; request coalescing at the edge.)*
2. Transcoding a 2-hour 4K video takes 6 hours on one machine. *(Split into GOP-aligned chunks and encode them in parallel, then stitch the manifest.)*
3. Storage cost doubles every year. *(Encode long-tail videos only in a few renditions on demand; move cold originals to archive tiers; better codecs for popular videos.)*
4. Make it live streaming. *(Ingest via RTMP/SRT or WebRTC, encode in real time, short segments or low-latency HLS, no full pipeline.)*
5. View counts must not be inflated by bots. *(Count asynchronously, validate views, hold counts for review before showing large jumps.)*

**Must answer (security, privacy, operations):**

- Private and unlisted videos: how a CDN-cached segment stays private (signed URLs or tokens)
- Copyright matching on upload
- Malicious video files that exploit decoders (sandboxed transcoding)

**Phase it (MVP → Growth → Scale):** MVP: upload to object storage, one transcoding job per video into 3 renditions, HLS via a CDN. Growth: resumable uploads, chunked parallel encoding, full ladder, view counter via stream. Scale: per-title encoding, AV1 for popular videos, CDN pre-warming, cold storage tiers, edge caches inside ISPs.

Score yourself with the [rubric](README.md#scoring-rubric).
