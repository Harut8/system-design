# LLM Chat Assistant (Design ChatGPT): Design Document

An interview-length design for the [chat assistant task](../tasks/chatgpt.md). The core idea:
most of the system is an ordinary chat product, and the interview is won on the parts LLMs
change: **long streaming responses, GPU scheduling, fairness between tiers, and cost that grows
with context**.

For the serving engine internals (continuous batching, paged KV cache, speculative decoding) see
the [ML inference platform solution](ml-inference-platform-design.md); this design treats the
engine as a component and focuses on the product around it.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Peak prompts | 20K/s | Request routing and admission run at this rate; easy for CPU services. |
| Output tokens | ~500 per response | 20K/s × 500 = **10M output tokens/s** at peak. |
| Decode throughput per GPU replica | Assume ~20K tokens/s for one 8-GPU replica with continuous batching (model and hardware dependent) | 10M / 20K ≈ **500 replicas ≈ 4,000 GPUs** for decode alone. The GPU fleet is the cost and the bottleneck. |
| Input tokens (prefill) | 20K/s × 2K = **40M input tokens/s** before prefix-cache hits | At an assumed 70-80% hit rate, ~8-12M tokens/s of compute-bound prefill remain. Size a prefill pool (or extra replicas) from load tests; fleet = decode + prefill + ~30% headroom. |
| Concurrent streams | ~120K | Long-lived HTTP connections on the edge tier; ~240 streams per replica. |
| Prompt length | Grows with conversation; 2K tokens typical, 100K+ for long chats | Prefill cost and KV-cache memory grow with it; long chats need active cost control. |

State the assumption behind the GPU number and how you would measure it (load test the engine
with the real prompt-length mix). The interviewer cares that you size GPUs, not that you know
the exact tokens/s.

---

## 2. API

```text
POST /conversations                                  → {conversation_id}
POST /conversations/{id}/messages                    {content, parent_message_id, model?}
     Idempotency-Key                                 → 202 {message_id, stream_url}
GET  /streams/{message_id}?offset=N                  SSE: token events from offset N, then [DONE]
POST /streams/{message_id}/cancel
GET  /conversations?cursor=                          list
GET  /conversations/{id}/messages?cursor=            history
DELETE /conversations/{id}
```

Starting generation and reading the stream are separate calls. That separation is what lets a
client reconnect to a stream that is still being generated.

**No dual write on POST:** input moderation, rate limits and admission run first, so a rejected
request writes nothing. Then one transaction inserts the user message and an assistant row with
`status=queued` (plus an outbox entry); the job is enqueued from the outbox after commit. A
sweeper re-enqueues rows stuck in `queued` (dispatch skips duplicates, 5.5) and marks them
`failed` past a maximum wait; a `streaming` row whose worker stopped heartbeating is resumed
elsewhere (section 6) or marked `failed` once retries run out. The `Idempotency-Key` is stored
under a unique `(user_id, key)` constraint in the same transaction, so a repeated or concurrent
retry returns the existing `message_id` instead of starting a second generation.

**Why SSE:** tokens flow one way, server to client. SSE is plain HTTP, passes through proxies and
CDNs, and has a built-in reconnect with `Last-Event-ID`. WebSocket would add state with no benefit.

---

## 3. Data model

```text
conversations   (conversation_id PK, user_id, title, model, created_at, updated_at, summary?,
                summary_through_message_id?, deleted_at)
messages        (conversation_id, message_id) PK, parent_message_id, role, content, model, token_counts,
                status: queued | streaming | complete | cancelled | failed, attempt, idempotency_key, created_at
stream_buffer   (Redis stream, TTL ~10 min): message_id → token chunks (text + token ids) with offsets,
                status, current attempt
usage           (user_id, day) → tokens_in, tokens_out, by model                          rate limits and billing
```

Messages are partitioned by `conversation_id` (wide-column or sharded Postgres). `parent_message_id`
allows edits and regenerations as branches without rewriting history.

---

## 4. High-level design

```text
 Client ──POST message──▶ ┌──────────┐   ┌──────────────┐  enqueue  ┌───────────────────────────┐
   │                      │ Chat API │──▶│ Admission &  │──────────▶│ Inference router          │
   │                      │          │   │ rate limits  │  by tier  │ (queues per tier/model,   │
   │                      └────┬─────┘   │ (tokens/min) │           │  prefix-cache affinity)   │
   │                           │         └──────────────┘           └─────────────┬─────────────┘
   │   user + asst rows, 1 txn │                                                  │ dispatch
   │                           ▼                                                  ▼
   │                  ┌──────────────────┐                      ┌───────────────────────────────┐
   │                  │ Conversation     │◀── final message ────│ GPU workers: serving engine   │
   │                  │ store            │                      │ (continuous batching, paged   │
   │                  └──────────────────┘                      │  KV cache, prefix caching)    │
   │                                                            └─────────────┬─────────────────┘
   │                                                     tokens (as produced) │
   │                                                                          ▼
   └──GET /streams/{id}?offset (SSE)──▶ ┌──────────────┐  read  ┌───────────────────────────────┐
                                        │ Stream edge  │◀───────│ Stream buffer (Redis stream)  │
                                        └──────────────┘        └───────────────────────────────┘
   Side paths: input moderation (sync, with timeout); output moderation (on chunks); usage metering;
   evals on sampled traffic
```

---

## 5. Deep dives

### 5.1 Streaming that survives reconnects and deploys

- The GPU worker publishes each chunk of tokens with an increasing **offset** to the stream
  buffer (a Redis stream keyed by `message_id`), and the final text to the conversation store.
- The stream edge reads from the buffer and writes SSE events with `id: <offset>`. If the
  client's connection drops, it reconnects with `Last-Event-ID` (or `?offset=`) to any edge server
  and continues where it left off. Generation never depended on the client's connection. If the
  buffer has already expired, the edge serves the stored message instead. Every stream read
  checks that the caller owns the message and its conversation is not deleted.
- If the client is gone for good, generation still finishes (it is cheap to finish, and the user
  will see it in history) unless the user cancelled.
- **Deploys:** edge servers drain by closing streams gracefully; clients reconnect elsewhere with
  their offset. GPU workers drain by taking no new requests and finishing in-flight ones; a long
  answer can take minutes, so the drain timeout is long and rollouts are gradual.

### 5.2 Routing and scheduling on GPUs

- **Continuous batching** in the engine keeps GPUs busy: new requests join the running batch at
  every decode step instead of waiting for a batch to finish. Throughput is bounded by KV-cache
  memory (how many tokens of context fit), not just compute.
- **Prefix-cache affinity:** a continuing conversation shares its whole history with the previous
  turn. Route it to the worker that likely still holds that prefix in its KV cache (consistent
  hashing on `conversation_id`, with a bounded-load fallback). A cache hit skips most of the
  prefill, cutting TTFT and GPU time.
- **Prefill vs decode:** prefill (reading the prompt) is compute-heavy and bursty; decode
  (generating tokens) is memory-bandwidth-heavy and steady. First use **chunked prefill**: split a
  long prompt into chunks interleaved with decode steps so a 100K-token prompt does not stall
  everyone's decode. At scale, run them on separate worker pools (disaggregated serving).
- **Load signal:** the router balances on queue depth and free KV-cache blocks reported by each
  worker, not on request count, because requests differ wildly in cost.

### 5.3 Fairness between users and tiers

- **Limits in tokens, not requests.** A request can cost 100 tokens or 200K. Rate limits are
  token buckets on input + output tokens per user per minute and per day, with tier-specific sizes.
- **Separate queues per tier** with weighted fair scheduling, with shares counted in tokens (GPU
  work), not requests (for example paid gets 70%, free 30%; free can borrow idle paid capacity,
  and only that borrowed work is preempted first, so free never drops below its share).
- **Admission control under overload:** when queue wait for a tier exceeds its TTFT budget,
  reject new free-tier requests early with a clear "at capacity, try again" (and a retry-after)
  rather than letting everyone time out. Lower the free tier's max output length and route it to
  a smaller model before rejecting outright.
- **Per-user concurrency caps** (for example 2 streams at once on free) stop one script from
  occupying hundreds of batch slots.

### 5.4 Cost as conversations grow

Each turn resends the whole conversation, so turn N costs roughly N times turn 1 in prefill.

1. **Prompt/prefix caching** (5.2) makes repeated history cheap on the GPU while it is warm.
2. **Context budget per tier:** beyond it, older turns are **summarized** into a running summary
   stored on the conversation, and only the last K turns go in verbatim. The summary records the
   last message it covers; a branch (edit or regenerate) whose ancestors do not include that
   message rebuilds its own summary instead of inheriting another branch's history. Re-summarize
   in large steps, not every turn, so the prompt prefix stays stable and keeps hitting the cache.
3. **Retrieval over history** for very long chats: embed old turns and pull only relevant ones.
4. Tell users when a conversation is very long ("start a new chat for best results"); this is a
   product decision as much as an engineering one.

### 5.5 Cancellation

- **Still queued:** `POST /cancel` sets the row `queued → cancelled` and removes the job from its
  tier queue. Dispatch is itself a conditional update (`queued → streaming` only if still
  `queued`), so a job that was already popped, or re-enqueued by the sweeper, is skipped and never
  reaches a GPU.
- **Running:** the API pushes the cancel to the owning worker (the router knows which), which
  calls the engine's abort for that sequence and frees its KV-cache blocks at once. No polling of
  Redis on every decode step. The cancel also closes the stream buffer with a `cancelled` event, so
  readers stop, and a worker that missed the push (cancel raced with dispatch) has its next append
  rejected and aborts. Freeing GPU memory matters more than the HTTP response.
- **Cancel vs complete race:** cancel is a conditional update (`queued | streaming → cancelled`
  only if still in one of those states), so a cancel never overwrites a `complete` message; the
  partial text is kept with the cancelled one.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| GPU worker dies mid-generation | The worker's heartbeat stops. Another worker takes the row over with a conditional update that bumps `attempt` (skipped if the row was cancelled meanwhile) and fences the buffer to the new attempt, so appends from the old worker, if it was only slow, are rejected and it aborts. The new worker, on the same model version as the row, re-prefills the prompt plus the tokens already committed to the stream buffer and continues decoding from that offset (sampling again from scratch would produce different text). The buffer stores token ids with each chunk's offset, and the new worker resumes from those ids, because re-tokenizing the committed text can split it differently. The client sees a pause, never rewritten text |
| Stream buffer node lost | Clients reconnect; the worker republishes from its in-memory sequence; if lost entirely, the message completes in the store and shows on refresh |
| Region out of GPUs | New conversations route to another region; continuing ones stay put unless the wait exceeds the TTFT budget (then recompute the prefix in the new region) |
| Moderation service slow | Input check has a strict timeout. On timeout the category is unknown, so decide by account: fail open for established low-risk accounts (with async review of the prompt), fail closed for new or flagged accounts. Output is checked in chunks alongside streaming |
| Bad model release | Canary on a few percent with online quality and safety metrics; automatic rollback on regressions |

---

## 7. Safety, privacy and abuse

- **Moderation:** fast classifiers on input before queuing; output checked on streamed chunks,
  able to stop a stream. Policy decisions logged for review.
- **Prompt injection** matters once tools or browsing are added: content from tools is untrusted
  data, never instructions; tool calls with side effects need user confirmation.
- **Privacy:** conversations encrypted at rest, visible only to the owner; clear retention and
  deletion (delete cancels any running generation, drops its stream buffer, and removes messages,
  summaries and history embeddings; backups expire on schedule); an opt-out of
  training use; access by staff only through audited, ticketed tools.
- **Abuse:** token limits, concurrency caps, account and payment reputation, detection of
  automated scraping through the free tier.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Chat API, Postgres, one model on a serving engine with continuous batching, SSE | Reconnects lose answers; GPU queue spikes |
| Growth | Resumable streams with offsets, prefix-affinity routing, tier queues and token limits, prompt caching, summaries | GPU cost per user rising with chat length; TTFT spikes from long prompts |
| Scale | Multi-region GPU pools, disaggregated prefill/decode, retrieval over history, canary rollouts with online evals | |

What not to build yet: your own serving engine (use vLLM, SGLang or TensorRT-LLM), cross-region
KV-cache transfer.

---

## 9. What changes by level

- **Mid:** a clean chat API and data model, SSE streaming, a queue in front of GPUs.
- **Senior:** TTFT as the key metric, resumable streams, token-based limits, continuous batching
  and prefix-cache routing, cancellation that frees GPU memory.
- **Staff:** sizes the GPU fleet from tokens/s, tier fairness and admission under overload,
  context cost strategy, disaggregated serving, safe model rollouts with online evals.

---

## 10. Trade-offs at a glance

| Decision | Chosen | Given up | Flips when |
|---|---|---|---|
| Transport | SSE with offsets | Two-way channel | Voice or real-time tools need two-way (WebSocket/WebRTC) |
| Generation lifecycle | Decoupled from the client connection | Some wasted tokens for abandoned chats | Cost pressure: stop after the client is gone for N seconds |
| Routing | Prefix-cache affinity with bounded load | Perfectly even load | Cache hit rate is low (short chats) |
| Limits | Tokens per minute per tier | Simple request counts | Rarely; add request caps alongside token caps for abuse |
| Long context | Summaries + recent turns | Perfect recall of old turns | Paid tier with very large context budget |
