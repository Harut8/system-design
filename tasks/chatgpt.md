## System Design Task: LLM Chat Assistant (Design ChatGPT)

### Problem Statement

Design the product side of a chat assistant like ChatGPT or Claude: users type a prompt, watch
the answer stream back token by token, come back later to old conversations, and continue them.
Assume you run your own models on your own GPU fleet.

The question tests how **LLM serving changes ordinary system design**: responses take seconds to
minutes, the expensive resource is GPU time rather than CPU, cost grows with conversation length,
and users judge speed by the first token, not the last.

---

### Functional Requirements

1. Send a message in a conversation and receive a streamed response.
2. List past conversations and resume any of them with full context.
3. Stop a response mid-stream.
4. Free and paid tiers: paid users get faster, more reliable responses and higher limits.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Daily active users | 200M |
| Peak prompts | 20K/s |
| Concurrent streaming responses | ~120K at peak |
| Time to first token (TTFT) | p95 under 1 s for paid, under 3 s for free |
| Streaming | No visible stall longer than 2 s once tokens flow |
| Durability | A completed response is never lost; a conversation survives device switches |
| Cost | GPU spend per conversation is bounded even for very long chats |

### Out of Scope

Model training, tool use and browsing, images and voice, enterprise admin. (Mention how the design
would extend to tools.)

---

### What You Should Deliver

1. Requirements, the numbers that matter (including a rough GPU count), and the API.
2. Data model for conversations and messages.
3. High-level architecture from client to GPU.
4. Deep dives:
   - Streaming tokens to the client and surviving reconnects and deploys
   - Routing and scheduling requests across GPU workers (batching, KV-cache reuse)
   - Keeping heavy users from starving everyone while giving paid tiers priority
   - Controlling cost as conversations grow without the assistant "forgetting"
   - Cancelling a response and reclaiming the GPU
5. Failure handling, safety and abuse, model rollouts, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/chatgpt-design.md) · [ML inference platform](ml-inference-platform.md) · [LLM gateway](llm-gateway.md) · [Context engineering](../ai-rag/06-context-engineering.md) · [Guardrails and prompt injection](../ai-rag/17-safety-guardrails-and-prompt-injection.md) · [LLM inference observability](../gpu-observability/14-llm-inference-observability.md) · [Load control](../distributed-systems/34-adaptive-load-control-and-backpressure.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. The user's phone switches from Wi-Fi to cellular halfway through a 3-minute answer. *(Generation continues server-side into a buffer; the client reconnects with the last token offset and resumes.)*
2. A new model version must roll out while 120K responses are streaming. *(Drain: new requests go to new workers; old workers finish their streams; no stream is cut.)*
3. Free-tier traffic triples after a viral launch. *(Admission control by tier, queue with honest wait messages, shorter max output, smaller model for free tier.)*
4. A 300-message conversation now costs 50× a new one per turn. *(Prompt caching, summarization of older turns, retrieval over history, context limits per tier.)*
5. GPUs in one region are full but another region has spare capacity. *(Cross-region routing for new conversations; cost of moving KV cache vs recomputing.)*

**Must answer (security, privacy, operations):**

- Where prompts and responses are stored, who can read them, and how deletion works
- Moderation on input and output without adding a second of latency
- How you measure that a new model is better before sending everyone to it

**Phase it (MVP → Growth → Scale):** MVP: chat API, Postgres conversations, one model behind a serving engine with continuous batching, SSE streaming. Growth: resumable streams, prefix-cache-aware routing, per-tier queues and token budgets, prompt caching. Scale: multi-region GPU pools, disaggregated prefill/decode, summarization and memory, canary model rollouts with online evals.

Score yourself with the [rubric](README.md#scoring-rubric).
