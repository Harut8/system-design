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
| Decode throughput per GPU replica | Assume ~20K tokens/s for one 8-GPU replica with continuous batching (model and hardware dependent) | 10M / 20K ≈ **500 replicas ≈ 4,000 GPUs**, plus ~30% headroom. The GPU fleet is the cost and the bottleneck. |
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

**Why SSE:** tokens flow one way, server to client. SSE is plain HTTP, passes through proxies and
CDNs, and has a built-in reconnect with `Last-Event-ID`. WebSocket would add state with no benefit.

---

## 3. Data model

```text
conversations   (conversation_id PK, user_id, title, model, created_at, updated_at, summary?, deleted_at)
messages        (conversation_id, message_id) PK, parent_message_id, role, content, model, token_counts,
                status: streaming | complete | cancelled | failed, created_at
stream_buffer   (Redis, TTL ~10 min): message_id → list of token chunks with offsets, status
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
   │        store user message │                                                  │ dispatch
   │                           ▼                                                  ▼
   │                  ┌──────────────────┐                      ┌───────────────────────────────┐
   │                  │ Conversation     │◀── final message ────│ GPU workers: serving engine   │
   │                  │ store            │                      │ (continuous batching, paged   │
   │                  └──────────────────┘                      │  KV cache, prefix caching)    │
   │                                                            └─────────────┬─────────────────┘
   │                                                     tokens (as produced) │
   │                                                                          ▼
   └──GET /streams/{id}?offset (SSE)──▶ ┌──────────────┐  read  ┌───────────────────────────────┐
                                        │ Stream edge  │◀───────│ Stream buffer (Redis/pub-sub) │
                                        └──────────────┘        └───────────────────────────────┘
   Side paths: input/output moderation (async classifiers), usage metering, evals on sampled traffic
```

---

## 5. Deep dives

### 5.1 Streaming that survives reconnects and deploys

- The GPU worker publishes each chunk of tokens with an increasing **offset** to the stream
  buffer (a Redis stream keyed by `message_id`), and the final text to the conversation store.
- The stream edge reads from the buffer and writes SSE events with `id: <offset>`. If the
  client's connection drops, it reconnects with `Last-Event-ID` (or `?offset=`) to any edge server
  and continues where it left off. Generation never depended on the client's connection.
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
  (generating tokens) is memory-bandwidth-heavy and steady. At scale, run them on separate worker
  pools (disaggregated serving) so a 100K-token prompt does not stall everyone's decode.
- **Load signal:** the router balances on queue depth and free KV-cache blocks reported by each
  worker, not on request count, because requests differ wildly in cost.

### 5.3 Fairness between users and tiers

- **Limits in tokens, not requests.** A request can cost 100 tokens or 200K. Rate limits are
  token buckets on input + output tokens per user per minute and per day, with tier-specific sizes.
- **Separate queues per tier** with weighted fair scheduling (for example paid gets 70% of
  dispatch slots, free 30%, and free can use idle paid capacity but is preempted first).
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
   stored on the conversation, and only the last K turns go in verbatim.
3. **Retrieval over history** for very long chats: embed old turns and pull only relevant ones.
4. Tell users when a conversation is very long ("start a new chat for best results"); this is a
   product decision as much as an engineering one.

### 5.5 Cancellation

`POST /cancel` sets a flag in the stream buffer; the worker checks it between decode steps,
stops, frees the sequence's KV-cache blocks and marks the message `cancelled` with the partial
text. Freeing GPU memory immediately matters more than the HTTP response.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| GPU worker dies mid-generation | The router sees the stream stop; it re-runs the request on another worker from the start, and the client sees a short pause (the new tokens replace from the last committed offset, or the message restarts with a notice) |
| Stream buffer node lost | Clients reconnect; the worker republishes from its in-memory sequence; if lost entirely, the message completes in the store and shows on refresh |
| Region out of GPUs | New conversations route to another region; continuing ones stay put unless the wait exceeds the TTFT budget (then recompute the prefix in the new region) |
| Moderation service slow | Input check has a strict timeout and fails open for low-risk categories, closed for high-risk ones; output is checked in chunks alongside streaming |
| Bad model release | Canary on a few percent with online quality and safety metrics; automatic rollback on regressions |

---

## 7. Safety, privacy and abuse

- **Moderation:** fast classifiers on input before queuing; output checked on streamed chunks,
  able to stop a stream. Policy decisions logged for review.
- **Prompt injection** matters once tools or browsing are added: content from tools is untrusted
  data, never instructions; tool calls with side effects need user confirmation.
- **Privacy:** conversations encrypted at rest, visible only to the owner; clear retention and
  deletion (delete removes messages and summaries; backups expire on schedule); an opt-out of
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
| Limits | Tokens per minute per tier | Simple request counts | Never for LLMs |
| Long context | Summaries + recent turns | Perfect recall of old turns | Paid tier with very large context budget |
