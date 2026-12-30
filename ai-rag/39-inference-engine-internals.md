# 39 — Inference engine internals for engineers

> **Prerequisites:** [`appendix-e-deployment-and-compute.md`](appendix-e-deployment-and-compute.md) §6–§7 (the serving
> stack, GPU sizing, why RAG is prefill-heavy), [`../solutions/ml-inference-platform-design.md`](../solutions/ml-inference-platform-design.md)
> §6 (PagedAttention, prefix caching and speculative decoding in a platform design). Useful:
> [`../gpu-observability/14-llm-inference-observability.md`](../gpu-observability/14-llm-inference-observability.md)
> (TTFT, ITL, cache hit rate as metrics), [`23-multi-llm-model-gateway.md`](23-multi-llm-model-gateway.md) (routing above
> the engine).
>
> **THESIS:** An LLM request has two jobs with opposite shapes. Prefill reads the prompt in one large, compute-heavy
> pass. Decode writes one token at a time and spends most of each step moving weights and cache from memory. Almost
> every engine feature (chunked prefill, paged KV, prefix caching, disaggregation, cache-aware routing, speculative
> decoding) exists to keep one job from slowing the other, or to avoid redoing prefill. Choose features by which SLO
> you miss, and measure goodput, not peak tokens per second.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Two phases with opposite shapes](#1-two-phases-with-opposite-shapes)
2. [The KV cache, in bytes](#2-the-kv-cache-in-bytes)
3. [Scheduling: continuous batching and chunked prefill](#3-scheduling-continuous-batching-and-chunked-prefill)
4. [Reusing work: prefix caching and KV offload](#4-reusing-work-prefix-caching-and-kv-offload)
5. [Prefill and decode on separate machines](#5-prefill-and-decode-on-separate-machines)
6. [Routing across replicas](#6-routing-across-replicas)
7. [Speculative decoding](#7-speculative-decoding)
8. [Mixture-of-experts serving, briefly](#8-mixture-of-experts-serving-briefly)
9. [Metrics that decide](#9-metrics-that-decide)
10. [The 2026 open-source stack](#10-the-2026-open-source-stack)
11. [A tuning order](#11-a-tuning-order)
12. [Anti-patterns](#12-anti-patterns)
13. [Interview questions](#13-interview-questions)
14. [Sources](#sources)

---

## Start here — the whole chapter in plain words

**The problem.** A team self-hosts a 70B model for a RAG product. Prompts are 8,000 tokens of retrieved text, answers
are 300 tokens. Under load, users complain that answers "stutter": words arrive in bursts, with pauses of half a
second. The GPUs show 90% utilisation. Adding replicas helps a little and costs a lot.

**Why.** Each time a new 8,000-token prompt is processed, the GPU is busy with it, and every answer being written on
that GPU pauses. That's prefill getting in decode's way.

**What to do, in order.**

1. Measure time to first token (TTFT) and the gap between tokens (ITL) separately, at p50 and p99 (§9).
2. Turn on chunked prefill and tune its chunk size: smaller chunks smooth decode, larger ones speed up first tokens (§3).
3. Put the stable part of the prompt first so prefix caching can reuse it, and route requests to the replica that
   already has their prefix cached (§4, §6).
4. Only if tail ITL still misses its target at high load, move prefill and decode onto separate GPUs, and only with a
   fast link between them (§5).
5. Use speculative decoding for latency at low to medium load. Check that it doesn't slow you down at peak (§7).

### Terms used in this chapter

| Term | Meaning |
|---|---|
| **Prefill** | Processing the whole prompt in one pass and building its KV cache |
| **Decode** | Generating output tokens one at a time, each step reading the KV cache |
| **KV cache** | The keys and values of every earlier token, kept so they aren't recomputed |
| **TTFT** | Time to first token: queueing plus prefill plus the first decode step |
| **ITL / TPOT** | Inter-token latency, also called time per output token |
| **Goodput** | Requests per second served *within* both the TTFT and ITL targets |
| **Arithmetic intensity** | Calculations done per byte read from memory. Low means memory-bound |
| **Disaggregation** | Running prefill and decode on different GPUs and moving the KV cache between them |
| **Speculative decoding** | A cheap method guesses several tokens; the big model checks them all in one pass |
| **EPP** | Endpoint picker: the component that chooses a replica for each request |

---

## 1. Two phases with opposite shapes

> **In plain words.** Prefill is like reading a long document at once: lots of maths, done in parallel. Decode is like
> writing word by word, where each word needs a trip to the bookshelf for every page of notes.
>
> **Real-world example.** On one GPU, a 300-token answer takes 300 decode steps. Each step reads all the model's
> weights from GPU memory, even though it produces one token per sequence.

| | Prefill | Decode |
|---|---|---|
| Work per step | All prompt tokens at once | One new token per sequence |
| Limited by | Compute | Memory bandwidth (weights and KV cache) |
| Sets | TTFT | ITL, and so total time for long answers |
| Gets cheaper with | Prefix caching (skip it) | Larger batches (share each weight read), speculative decoding |

**Why decode is memory-bound.** In a decode step, each weight is read once and used for about two floating-point
operations per token in the batch. With 16-bit weights that is about one operation per byte for each token in the
batch. A GPU can do far more operations per byte it reads: Google DeepMind's *Scaling Book* puts the crossover for
bf16 on an H100 at about 295 tokens per batch (240 on a TPU v5e). Below that, the linear layers wait on memory.
Attention is worse: each sequence reads its *own* KV cache, so bytes grow with the batch as fast as work does, and
the book concludes decode attention is basically always bandwidth-bound.

Two consequences:

- **Batching helps decode a lot,** until the batch reaches the crossover or the KV cache fills memory.
- **Long contexts hurt decode,** because every step reads the whole KV cache of every sequence.

---

## 2. The KV cache, in bytes

> **In plain words.** The KV cache is usually what limits how many requests fit on a GPU, not the weights.
>
> **Real-world example.** A 70B model in 16-bit weights takes about 140 GB. Each 10,000-token request adds about 3 GB
> of KV cache. Fifty such requests need more memory than the weights.

**Per token:**

```
KV bytes per token = 2 (K and V) × layers × KV heads × head dimension × bytes per value
```

| Model (bf16 KV) | Layers | KV heads | Head dim | Per token | 10,000-token prompt |
|---|---|---|---|---|---|
| Llama-3.1-70B | 80 | 8 | 128 | 2 × 80 × 8 × 128 × 2 = 327,680 B = **320 KiB** | ≈ 3.3 GB |
| Qwen2.5-7B | 28 | 4 | 128 | 2 × 28 × 4 × 128 × 2 = 57,344 B = **56 KiB** | ≈ 0.57 GB |

Both per-token figures match those in vLLM's September 2026 guide to disaggregated serving. Grouped-query
attention (8 KV heads instead of 64 query heads) is why the 70B number is that small. RAG makes this bigger than
chat does: long prompts, short answers ([appendix E §7.2.1](appendix-e-deployment-and-compute.md#721-the-rag-specific-delta-on-vram-kv-cache-is-bigger-than-you-think)).

**Making it smaller or cheaper.**

| Lever | Effect | Cost |
|---|---|---|
| **PagedAttention** (vLLM, 2023) | Stores the cache in fixed-size blocks, like OS pages, so almost nothing is wasted on fragmentation. The paper reported 2–4× throughput at the same latency against earlier systems | Now standard in every engine |
| **FP8 KV cache** | Half the bytes of bf16, so more tokens fit | Quality risk; vLLM's docs default scales to 1.0 and recommend calibrating them. Some layers can be kept at full precision |
| **Smaller formats on new hardware** | vLLM supports NVFP4 KV for some models on Blackwell GPUs | Narrow support so far |
| **Offload to CPU memory or SSD** (§4) | Keeps evicted prefixes for later reuse | Transfer time on reuse |

---

## 3. Scheduling: continuous batching and chunked prefill

> **In plain words.** Don't wait for a whole batch to finish before starting new requests. And don't let one long
> prompt stop every answer in progress: cut it into pieces.
>
> **Real-world example.** Without chunking, a 32,000-token prompt arrives and every user on that GPU sees their answer
> freeze until it is processed.

**Continuous batching.** Orca (OSDI 2022) introduced scheduling at the level of each model step instead of each
request: finished sequences leave the batch and new ones join at the next step. Every current engine does this.

**Chunked prefill.** Sarathi-Serve (2024) splits a long prefill into chunks and mixes each chunk with ongoing decode
steps, so decode never stalls for long. It reported 2.6× to 5.6× more serving capacity under tail-latency targets,
depending on model and hardware.

In vLLM's current engine, chunked prefill is on by default and the scheduler gives each step a token budget,
`max_num_batched_tokens`, shared by prompt and output tokens, with decode prioritised. Its tuning docs describe the
trade-off:

| Chunk budget | Effect |
|---|---|
| Smaller (for example 2,048) | Better ITL: decode is interrupted by smaller prefill pieces |
| Larger (above 8,192) | Better TTFT and throughput, especially for smaller models on large GPUs |

**What chunking doesn't fix.** The DistServe authors' 2025 retrospective notes that one large prefill can still
inflate decode time per token by 2× to 30× under bursty load. Chunking reduces interference. It doesn't remove it.
That residue is the case for §5.

---

## 4. Reusing work: prefix caching and KV offload

> **In plain words.** If two requests start with the same tokens, compute that start once and reuse it.
>
> **Real-world example.** Every request starts with the same 3,000-token system prompt and tool list. With prefix
> caching, only the first request pays for that prefill.

| System | How it finds a reusable prefix |
|---|---|
| vLLM automatic prefix caching | Hashes each full block from its tokens *and the hash of everything before it*, so a block matches only if the whole prefix matches. Only full blocks are cached. Cache salts can keep tenants apart |
| SGLang RadixAttention | Keeps prompts and generated text in a radix tree keyed by tokens, evicts least-recently-used leaves, and schedules requests to make the most of shared prefixes. The paper reported up to 6.4× throughput on prefix-heavy workloads |

**Prompt order decides the hit rate.** Because a block matches only when everything before it matches, put stable
content first (system prompt, tools, fixed instructions), then the retrieved documents, then the user's question.
The provider-side version of the same rule is in [`06` §12](06-context-engineering.md#12-prompt-caching-and-context-reuse).
A per-user timestamp at the top of the prompt makes every block unique.

**Keep more than fits on the GPU.** Evicted prefixes can move to CPU memory, local SSD or a shared store instead of
being thrown away:

| Tool | What it does | What its authors report |
|---|---|---|
| LMCache | KV cache layer for vLLM and SGLang across GPU, CPU, storage and network; also used to move KV between prefill and decode | Up to 15× throughput on multi-round QA and document analysis |
| SGLang HiCache | A cache tree spanning GPU, host memory and external storage | Up to 6× throughput and up to 80% lower TTFT |
| Mooncake | Kimi's serving system, built around a cache pool on idle CPU memory and SSD | Up to 5.25× throughput in simulated scenarios within SLOs |

These are the projects' own numbers on workloads with a lot of reuse. A workload of unique prompts gains little.

---

## 5. Prefill and decode on separate machines

> **In plain words.** Give prefill and decode their own GPUs, so a long prompt never pauses anyone's answer. Then
> pay to copy each request's KV cache from one to the other.
>
> **Real-world example.** On two GPUs connected only by PCIe, the copy took about 1.3 seconds per 8,000-token prompt.
> Tail ITL improved a lot. TTFT tripled.

**The idea.** DistServe (2024) and Splitwise (2024) put prefill and decode on separate GPU pools, each sized and
parallelised for its own job. DistServe optimised *goodput*, requests served within both TTFT and ITL targets, and
reported serving 7.4× more requests or meeting 12.6× tighter targets. Mooncake built Kimi's production service
around the same split.

**What it buys and what it doesn't.** vLLM's docs are blunt: disaggregated prefill does *not* improve throughput.
It lets you tune TTFT and ITL separately and control tail ITL. The feature is still marked experimental there.

**The transfer.** Every request's KV cache must move from the prefill GPU to the decode GPU before its first token:

```
transfer time ≈ KV bytes per token × prompt tokens ÷ link bandwidth
Llama-3.1-70B, 10,000 tokens: 3.3 GB ÷ 50 GB/s (400 Gb/s) ≈ 65 ms, before overhead
```

That lands on TTFT for every request. Over PCIe without direct GPU-to-GPU copies, overhead dominates. vLLM's
September 2026 guide measured both sides on two L40S GPUs over PCIe, with Qwen2.5-7B and 8,000-token prompts:

| At this load | Collocated | Prefill and decode split |
|---|---|---|
| p99 ITL at 0.4 requests/s | 169 ms | 29 ms (never above 52 ms) |
| Median TTFT at 0.2 requests/s | 0.7 s | 2.2 s |

**When it pays.**

| Pays | Doesn't pay |
|---|---|
| p99 ITL misses its target under long prompts and high concurrency | TTFT is the binding constraint |
| A fast KV path: NVLink, InfiniBand or RoCE with RDMA | KV goes over slow PCIe or ordinary TCP |
| Steady high load, so both pools stay busy | Low or bursty traffic: one pool idles |
| Very large MoE models, where prefill and decode want different expert-parallel layouts (§8) | Small models that fit a single GPU comfortably |

The transport layer is usually NVIDIA's NIXL library, which moves data between GPU memory, CPU memory and storage
with pluggable backends. vLLM, SGLang, Dynamo and llm-d all offer disaggregation, and a 2025–2026 study re-examining
it found the benefits depend on load and the transfer medium.

---

## 6. Routing across replicas

> **In plain words.** With many replicas, *which* one gets a request matters as much as how fast each one is. Send a
> request to the replica that already holds its prefix, unless that replica is overloaded.
>
> **Real-world example.** Round-robin across eight replicas means a conversation's next turn lands on a replica that
> has never seen it, seven times out of eight. Every turn pays full prefill again.

| Router | How it chooses |
|---|---|
| Kubernetes Gateway API Inference Extension | An `InferencePool` (stable API, `inference.networking.k8s.io/v1`) groups model-server pods. An endpoint picker chooses a pod using live signals such as KV-cache use and queue length |
| llm-d inference scheduler | Filter, score, pick, all pluggable. The default profile scores by prefix-cache match and queue length. "Precise" mode reads cache events published by each vLLM pod |
| NVIDIA Dynamo KV router | A global prefix tree of which worker holds which blocks. Cost = `overlap_score_weight` × prefill blocks + decode blocks. A higher weight favours TTFT, a lower one ITL |

The numbers vendors report are large because the workloads share prefixes. Red Hat's llm-d benchmark (Qwen3-32B, 8
replicas on 16 H100s, a synthetic workload of 150 shared-prefix groups) reported TTFT falling from 35 seconds to 120
milliseconds. The article itself notes that gains depend on prefix sharing. For your traffic, measure the share of
prompt tokens that repeat before you build this.

**Where this sits.** The engine router picks a *replica of one model*. The gateway in
[`23`](23-multi-llm-model-gateway.md) picks a *model or provider*. Keep both: they answer different questions.

---

## 7. Speculative decoding

> **In plain words.** Decode wastes compute because it's waiting on memory. Use that spare compute to check several
> guessed tokens at once. When the guesses are right, you get several tokens for the price of one step.
>
> **Real-world example.** For summarising a document, many output phrases copy the input. Guessing "the next tokens
> are the ones that followed this phrase in the prompt" is right often, and costs almost nothing.

**The guarantee.** Leviathan et al. and Chen et al. (both 2022–2023) showed a rejection-sampling rule that keeps the
output distribution of the large model unchanged. vLLM's docs add the production caveat: lossless up to hardware
numerics, and log-probabilities can vary with batch size.

**The arithmetic.** With acceptance rate α per guessed token, γ guessed tokens per step, and c the guess cost
relative to one big-model step (Leviathan et al.):

```
expected tokens per big-model step = (1 − α^(γ+1)) / (1 − α)
expected speedup                   = (1 − α^(γ+1)) / ((1 − α)(γ·c + 1))

α = 0.8, γ = 4, c = 0.05 → 3.36 tokens per step, ≈ 2.8× faster
α = 0.5, γ = 4, c = 0.05 → 1.94 tokens per step, ≈ 1.6× faster: long guesses are mostly wasted
```

**Where the guesses come from.**

| Method | Guess source | Notes |
|---|---|---|
| Draft model | A small model of the same family | Needs a matching tokenizer and its own memory |
| Medusa | Extra prediction heads on the big model | 2.2× to 3.6× reported |
| EAGLE, EAGLE-2, EAGLE-3 | A light head that predicts from the big model's internal features | EAGLE-3 reported up to 6.5× in its paper, and 1.38× throughput at batch 64 in SGLang |
| Multi-token prediction (MTP) | Heads trained with the model | DeepSeek-V3 reported 85–90% acceptance of the second token and 1.8× tokens per second |
| N-gram / prompt lookup | Matching text in the prompt | Nearly free; strong for summarisation, RAG and code editing |

**When it hurts.** Speculation spends compute to save memory reads. At high load the engine becomes compute-bound
and the spare compute is gone. vLLM's 2024 measurements on Llama-3-70B showed up to 2.8× speedup at low load and a
1.4× to 1.8× *slowdown* at high load. A 2026 Red Hat test of EAGLE-3 on a gpt-oss model saw about 20% more throughput
that held up to 200 concurrent requests, so the break-even depends on model and method. MagicDec (2024) showed
speedups can return at large batches with long contexts, where decode is again bound by KV reads.

**Practice.** Measure the acceptance length on your real traffic, not a benchmark. Enable it per deployment, and
check the curve of throughput against load before leaving it on at peak. "Acceptance rate" means different things
in different papers (per token, per position, second token only), so don't compare numbers across sources.

---

## 8. Mixture-of-experts serving, briefly

> **In plain words.** A mixture-of-experts model activates a few "experts" per token. Spread the experts across many
> GPUs and send each token to the GPUs holding its experts.

- **Expert parallelism (EP)** places different experts on different GPUs and exchanges tokens between them with
  all-to-all communication.
- **DeepSeek-V3's deployment** used a minimum unit of 32 GPUs with 32-way EP for prefill, and 320 GPUs with 320-way
  EP for decode. Prefill and decode wanted different layouts, which is a strong reason to disaggregate.
- **Wide EP in open engines.** vLLM's December 2025 write-up combined EP with data-parallel attention (so the
  compressed KV isn't duplicated across tensor-parallel shards), communication kernels from DeepEP, and expert load
  balancing that moves hot experts without a restart. It reported 2.2k tokens per second per H200, without giving
  the workload in the post.

If you serve a dense model on one node, skip this section.

---

## 9. Metrics that decide

> **In plain words.** Tokens per second is the number vendors quote. Goodput is the number your users feel.

| Metric | Definition | Watch for |
|---|---|---|
| TTFT | Submission to first non-empty token, including queueing | Rises with prompt length, queue depth and KV transfer (§5) |
| ITL / TPOT | Time between output tokens | Tools differ on whether the first token is included in the average |
| End-to-end latency | TTFT plus generation time | Dominated by ITL for long answers |
| Throughput | Output tokens per second across the system | Can rise while users get a worse experience |
| **Goodput** | Requests per second that meet *both* the TTFT and ITL targets | The number to optimise |
| Prefix cache hit rate | Share of prompt tokens served from cache | Tells you whether §4 and §6 work |
| Speculative acceptance length | Tokens accepted per verification step | Close to 1 means speculation only adds work |

Write the targets first (for example TTFT p99 under 1 second, ITL p99 under 50 ms), then measure goodput at several
loads. Every feature in this chapter moves one metric at the expense of another. GPU-level metrics for these are in
[`../gpu-observability/14-llm-inference-observability.md`](../gpu-observability/14-llm-inference-observability.md).

---

## 10. The 2026 open-source stack

Versions read on 2026-12-30. These move monthly, so treat the table as a dated snapshot.

| Project | Role | State in December 2026 |
|---|---|---|
| **vLLM** | Engine | The V1 engine is the only one; V0 is deprecated. 0.36.0 is the newest release, per release summaries dated 2026-12-25 |
| **SGLang** | Engine | 1.0.0 released 2026-12-04: hierarchical KV cache, disaggregation, a Rust router; unsupported flags now fail at startup |
| **TensorRT-LLM** | Engine (NVIDIA) | 1.3.0 stable; PyTorch is now its only backend. 1.4.0 in release candidates |
| **NVIDIA Dynamo** | Distributed serving layer over the engines | 1.8.0 (2026-12-17): KV-aware router, planner, KV block manager, NIXL transfer. Each release names the engine versions it was tested with |
| **llm-d** | Kubernetes-native distributed serving | 1.0 announced 2026-10-20; a CNCF Sandbox project. Scheduler, flow control, disaggregation over vLLM and SGLang |
| **Gateway API Inference Extension** | Kubernetes API for model-server pools | `InferencePool` is stable at v1. The endpoint picker implementation moved to the llm-d repository; older `InferenceModel` objects are gone |

For a first deployment, a single vLLM or SGLang server per node behind a cache-aware router covers most needs. Add
Dynamo or llm-d when you run many nodes, disaggregation or very large MoE models.

---

## 11. A tuning order

Each step is cheaper than the next. Stop when the targets hold.

1. **Set SLOs and measure goodput** at three load levels (§9).
2. **Fix the prompt order** for prefix caching (§4). Free.
3. **Tune the chunk budget** for the SLO you miss: smaller for ITL, larger for TTFT (§3).
4. **FP8 KV cache**, calibrated, if memory limits concurrency. Re-run quality evals (§2).
5. **Cache-aware routing** across replicas, if prompt tokens repeat (§6).
6. **Speculative decoding**, if ITL matters at low to medium load. Check peak (§7).
7. **KV offload**, if reusable prefixes are evicted before they are reused (§4).
8. **Disaggregation**, if tail ITL still misses at high load and you have a fast KV link (§5).

---

## 12. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Optimising tokens per second | Users see worse latency | Optimise goodput against written targets (§9) |
| Per-request data at the top of the prompt | Prefix cache never hits | Stable content first (§4) |
| Round-robin across replicas | Every turn pays full prefill | Cache-aware routing (§6) |
| Disaggregating over PCIe | TTFT triples | Fast links, or stay collocated (§5) |
| Disaggregating "for throughput" | No throughput gain | Use it for tail ITL (§5) |
| Speculative decoding on at all loads | Slower at peak | Check the load curve (§7) |
| FP8 KV with default scales and no evals | Quiet quality loss | Calibrate and evaluate (§2) |
| Mixing engine versions freely | Hard-to-reproduce bugs | Pin tested combinations (§10) |

---

## 13. Interview questions

**1. Why is decode memory-bound and prefill compute-bound?** Prefill processes many tokens per weight read, so the GPU
does lots of maths per byte. Decode produces one token per sequence per step, so each weight read does little work
until the batch is very large (about 295 tokens per batch for bf16 on an H100). Attention in decode reads each
sequence's own cache, so it stays memory-bound regardless.

**2. Users complain about stuttering answers under load. What do you check?** ITL p99 against TTFT, and whether stalls
line up with long prompts arriving. Then: chunked prefill and its budget, prefix-cache hit rate, batch size and
KV memory pressure (preemptions). Disaggregation last.

**3. Should we disaggregate prefill and decode?** Only if tail ITL misses its target at high load after chunked
prefill, and if KV can move over a fast link. It doesn't raise throughput, and the copy adds to every TTFT. Work out
the transfer: KV bytes per token × prompt length ÷ bandwidth.

**4. How does speculative decoding stay correct, and when does it slow things down?** A rejection-sampling rule keeps
the big model's distribution. It slows things down when the engine is compute-bound at high load, because checking
guesses costs compute that is no longer spare.

**5. Size the KV cache for 64 concurrent 8,000-token requests on Llama-3.1-70B.** 320 KiB per token × 8,000 × 64 ≈
168 GB in bf16, more than the 140 GB of weights. FP8 KV halves it. That is why the KV cache, not the weights, often
decides how many GPUs you need.

---

## Sources

Read on 2026-12-30:

- Google DeepMind, *How to Scale Your Model*, inference chapter: https://jax-ml.github.io/scaling-book/inference/
- NVIDIA, Mastering LLM techniques: inference optimization: https://developer.nvidia.com/blog/mastering-llm-techniques-inference-optimization
- vLLM docs: disaggregated prefill https://docs.vllm.ai/en/latest/features/disagg_prefill/ ; optimization and tuning
  https://docs.vllm.ai/en/latest/configuration/optimization.html ; prefix caching design
  https://docs.vllm.ai/en/latest/design/prefix_caching.html ; quantized KV cache
  https://docs.vllm.ai/en/latest/features/quantization/quantized_kvcache.html ; speculative decoding
  https://docs.vllm.ai/en/latest/features/speculative_decoding/ ; V1 guide https://docs.vllm.ai/usage/v1_guide.html
- vLLM blog: disaggregated serving guide (2026-09-29) https://vllm.ai/blog/2026-09-29-disaggregated-serving-guide ;
  speculative decoding (2024-10-17) https://vllm.ai/blog/2024-10-17-spec-decode ; wide EP (2025-12-17)
  https://vllm.ai/blog/2025-12-17-large-scale-serving
- Hao AI Lab, Disaggregated inference: 18 months later (2025-11-03): https://haoailab.com/blogs/distserve-retro/
- LMSYS: SGLang (2024-01-17) https://lmsys.org/blog/2024-01-17-sglang ; HiCache (2025-09-10)
  https://lmsys.org/blog/2025-09-10-sglang-hicache ; SGLang v1.0 (2026-12-04) https://www.lmsys.org/blog/2026-12-04-sglang-v1
- NVIDIA Dynamo release notes https://docs.nvidia.com/dynamo/reference/releases ; router
  https://docs.nvidia.com/dynamo/latest/components/router ; NIXL https://github.com/ai-dynamo/nixl ; TensorRT-LLM
  release notes https://nvidia.github.io/TensorRT-LLM/latest/release-notes.html
- llm-d v1.0 (2026-10-20) https://llm-d.ai/blog/llm-d-v1.0-state-of-the-art-inference-ready-for-day-2 ; CNCF
  (2026-03-24) https://cncf.io/blog/2026/03/24/welcome-llm-d ; Gateway API Inference Extension InferencePool
  https://gateway-api-inference-extension.sigs.k8s.io/api-types/inferencepool/ and releases
  https://github.com/kubernetes-sigs/gateway-api-inference-extension/releases
- Red Hat Developer: llm-d scheduling (2026-06-11)
  https://developers.redhat.com/articles/2026/06/11/intelligent-inference-scheduling-llm-d-red-hat-ai ; speculative
  decoding with gpt-oss (2026-04-16)
  https://developers.redhat.com/articles/2026/04/16/performance-improvements-speculative-decoding-vllm-gpt-oss
- Papers: Orca https://www.usenix.org/conference/osdi22/presentation/yu ; PagedAttention https://arxiv.org/abs/2309.06180 ;
  SGLang https://arxiv.org/abs/2312.07104 ; Sarathi-Serve https://arxiv.org/abs/2403.02310 ; DistServe
  https://arxiv.org/abs/2401.09670 ; Splitwise https://arxiv.org/abs/2311.18677 ; Mooncake https://arxiv.org/abs/2407.00079 ;
  revisiting disaggregation https://arxiv.org/abs/2601.08833 ; LMCache https://arxiv.org/abs/2510.09665 ; Leviathan et al.
  https://arxiv.org/abs/2211.17192 ; Chen et al. https://arxiv.org/abs/2302.01318 ; Medusa https://arxiv.org/abs/2401.10774 ;
  EAGLE https://arxiv.org/abs/2401.15077 ; EAGLE-2 https://arxiv.org/abs/2406.16858 ; EAGLE-3 https://arxiv.org/abs/2503.01840 ;
  DeepSeek-V3 https://arxiv.org/abs/2412.19437 ; MagicDec https://arxiv.org/abs/2408.11049 ; prompt lookup decoding
  https://github.com/apoorvumang/prompt-lookup-decoding

Most papers were read as abstracts; the speculative-decoding formulas were taken from the Leviathan et al. paper.
The vLLM 0.36.0 date comes from release summaries, not the GitHub page. The arithmetic in §2, §5, §7 and §13 is
worked here from those sources. Vendor and project benchmark numbers are their own, on workloads they chose.
