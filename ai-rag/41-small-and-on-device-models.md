# 41 — Small and on-device models

> **Prerequisites:** [`39-inference-engine-internals.md`](39-inference-engine-internals.md) §1–§2 (why decode is
> memory-bound, KV cache bytes), [`23-multi-llm-model-gateway.md`](23-multi-llm-model-gateway.md) §4 (routing). Useful:
> [`appendix-e-deployment-and-compute.md`](appendix-e-deployment-and-compute.md) §7 (sizing),
> [`08-evaluation-methodology.md`](08-evaluation-methodology.md) (evals per model version).
>
> **THESIS:** A small model on the user's device is the right choice for narrow tasks grounded in text the user already
> has: summarise, extract, classify, rewrite. It is the wrong choice for world knowledge and long multi-step reasoning.
> Treat it as one route in a hybrid system: check it is available, fall back to the cloud when it isn't, and test
> again whenever the operating system or browser updates the model under you.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [When local wins](#1-when-local-wins)
2. [What small models can and can't do](#2-what-small-models-can-and-cant-do)
3. [Memory arithmetic](#3-memory-arithmetic)
4. [Quantization formats](#4-quantization-formats)
5. [Platform models: Apple, Android, Chrome](#5-platform-models-apple-android-chrome)
6. [Bring your own model: browser and native runtimes](#6-bring-your-own-model-browser-and-native-runtimes)
7. [Small open models, December 2026](#7-small-open-models-december-2026)
8. [Hybrid routing between device and cloud](#8-hybrid-routing-between-device-and-cloud)
9. [Operational realities](#9-operational-realities)
10. [Distillation, and the terms that limit it](#10-distillation-and-the-terms-that-limit-it)
11. [Anti-patterns](#11-anti-patterns)
12. [Interview questions](#12-interview-questions)
13. [Sources](#sources)

---

## Start here — the whole chapter in plain words

**The problem.** A notes app wants "summarise this note" and "turn this into a to-do list". Sending every note to a
cloud model costs money per call, needs a network, and means users' private notes leave the phone. The phone already
has a small model built into the operating system.

**The catch.** The built-in model has a context of a few thousand tokens, knows little about the world, may not be
on older phones, and changes when the OS updates. Some users have it, some don't, and its answers can shift between
OS versions.

**What to do.**

1. Use the device model for narrow tasks on the user's own text (§1, §2).
2. Check it is available before each use, and fall back to a cloud model when it isn't (§8).
3. Keep inputs within its context window, or split them (§5).
4. Run your eval set again on every OS or browser release, because you can't pin the model version (§9).
5. If you bring your own model, size it by memory, not by parameter count alone (§3, §4).

### Terms used in this chapter

| Term | Meaning |
|---|---|
| **On-device** | The model runs on the user's phone, laptop or browser, not on your servers |
| **Platform model** | A model that ships with the OS or browser, such as Apple's on-device model or Gemini Nano |
| **Quantization** | Storing weights in fewer bits (for example 4 instead of 16) to save memory |
| **bpw** | Bits per weight, the average after quantization, including scales |
| **WebGPU** | A browser API that gives web pages access to the GPU |
| **Distillation** | Training a small "student" model to imitate a larger "teacher" |
| **PCC** | Apple's Private Cloud Compute: Apple-run servers for requests too large for the device |

---

## 1. When local wins

> **In plain words.** Local wins when the data is private, the task is small, the network is unreliable, or the
> volume is large and the per-call cost matters.
>
> **Real-world example.** A keyboard app rewrites sentences in a friendlier tone. That runs on millions of devices,
> dozens of times a day, offline, on text the user is typing. Cloud cost and latency would sink it.

| Signal | Favours on-device | Favours cloud |
|---|---|---|
| Data | Private, already on the device | Already in your servers |
| Task | Summarise, extract, classify, rewrite, proofread, short structured output | World knowledge, long reasoning, many tools, long documents |
| Input size | Fits a few thousand tokens | Tens of thousands of tokens |
| Network | Often offline or slow | Reliably online |
| Volume and cost | High volume, low value per call | Low volume, high value per call |
| Latency | Tight, and a round trip is noticeable | A second or two is fine |
| Device spread | Users have recent hardware | Users have a wide range of devices |
| Change control | You can live with the model changing under you | You need a pinned model |

Apple's own documentation draws the same line: its on-device model suits summarisation, entity extraction, text and
image understanding, refinement and game dialogue, and it points to Private Cloud Compute or a server model when you
need more reasoning or a larger context.

---

## 2. What small models can and can't do

> **In plain words.** A 2–4B model is a good *reader* and a poor *encyclopedia*. Give it the text; don't ask it for
> facts.
>
> **Real-world example.** "Summarise this email thread" works well. "Who won the 1998 World Cup?" may be answered
> confidently and wrongly.

- **Apple** describes its 2025 on-device model, about 3B parameters, as "not designed to be a chatbot for general
  world knowledge".
- **Artificial Analysis** (a benchmarking company) reported hallucination rates around 80% for 4B and 9B models of
  one 2026 small-model family on its knowledge benchmark. That is one benchmark built to expose missing knowledge,
  but it matches the pattern.
- **Context is small on platform models.** Apple's iOS 27 docs list 4–8K tokens on device against 32K on Private
  Cloud Compute, and suggest no more than three to five tools per request. The budget covers instructions, tool
  definitions, schemas and every response in the session.

**Design for that.** Ground every request in the user's content. Use guided or structured generation where the
platform offers it (Apple's `@Generable` types, structured output in Android's Prompt API, which Google lists as
experimental), and validate the output in code as in [`07`](07-generation-and-structured-output.md). Split long inputs
into chunks, summarise each, then combine.

---

## 3. Memory arithmetic

> **In plain words.** What fits on a device is decided by memory: weights plus KV cache plus the runtime. Parameter
> count alone misleads in both directions.
>
> **Real-world example.** A 3.8B model in 16-bit weights needs about 7.6 GB, more than most phones can spare. At about
> 4.5 bits per weight it needs about 2.1 GB.

```
weight bytes ≈ parameters × bits per weight ÷ 8
total        ≈ weights + KV cache (see 39 §2) + runtime and activations
```

| Model | Format | Weights |
|---|---|---|
| 3B | 2 bits per weight (Apple's 2025 on-device model, trained with quantization in mind) | ≈ 0.75 GB |
| 3.8B (Phi-4-mini) | 16-bit | ≈ 7.6 GB |
| 3.8B | GGUF `Q4_K` (≈ 4.5 bpw) | ≈ 2.1 GB |
| 8B | ≈ 4.5 bpw | ≈ 4.5 GB |

**Resident memory can be smaller than the file.** Some designs keep part of the model out of fast memory:

- Gemma 3n keeps per-layer embeddings on the CPU side; Google says the 5B and 8B raw-parameter models run in as
  little as 2 GB and 3 GB.
- Apple's 2026 "AFM 3 Core Advanced" is a 20B sparse model that activates 1–4B parameters at a time and stores the
  full model in flash, loading what a prompt needs.
- Google's LiteRT-LM reported a 2.58 GB Gemma 4 E2B file running with a 607 MB physical footprint on Apple mobile
  CPUs, by memory-mapping and caching weights.

**Then add the KV cache.** It grows with context. On small models with grouped-query attention it is modest at a few
thousand tokens, but a 32K context on a phone is a real cost. The formula is the same as in
[`39` §2](39-inference-engine-internals.md#2-the-kv-cache-in-bytes).

---

## 4. Quantization formats

> **In plain words.** Pick the format your runtime runs fast. Then check quality on your own task, because the loss is
> uneven across tasks.

| Format | Where it runs | Notes |
|---|---|---|
| GGUF k-quants (`Q4_K`, `Q5_K`, `Q6_K`, mixes like `Q4_K_M`) | llama.cpp on CPU, Metal, CUDA and more | 2–6 bit types in blocks of 256 weights with their own scales. `Q4_K` ≈ 4.5 bpw, `Q5_K` ≈ 5.5, `Q6_K` ≈ 6.6. "M"/"S" mixes give different tensors different types |
| AWQ | GPU kernels (vLLM, others) | Protects the ~1% of weight channels that matter most, chosen from activations. No backpropagation |
| GPTQ | GPU kernels | One-shot quantization using second-order information; 3–4 bits |
| Quantization-aware training (QAT) | Wherever the trained format runs | Train with quantization in the loop. Apple used it for 2-bit weights; Meta's quantized Llama 3.2 1B/3B used QAT with LoRA and reported 2–4× speedup and 41% less memory on a phone |
| MLX formats | Apple silicon | MLX uses Apple's unified memory, so CPU and GPU share arrays |

The MELTing-point study of on-device LLMs (2024) summed up the trade-off: inference on devices is mostly
memory-bound, and quantization makes it viable at a non-negligible accuracy cost. Measure that cost on your task.

---

## 5. Platform models: Apple, Android, Chrome

> **In plain words.** If the OS or browser already has a model, use it: no download for you, shared across apps, and
> often on dedicated hardware. Accept that you don't control which model it is.

State read on 2026-12-30:

| Platform | What you get | Limits that matter |
|---|---|---|
| **Apple Foundation Models framework** | Apple's on-device model with guided generation (`@Generable`), tool calling and token counting. From iOS 27 also Private Cloud Compute through the same framework, a `LanguageModel` protocol for other models, and image input | Needs a device that supports Apple Intelligence. On device: 4–8K context, unlimited use, offline. PCC: 32K context, a daily per-user limit, a managed entitlement. No API to pin or read the model version |
| **Android: Gemini Nano through AICore, ML Kit GenAI** | Task APIs (summarisation, proofreading, rewriting, image description) and a Prompt API, all using the device's single shared Gemini Nano | Device lists vary; a per-app quota "to protect battery life and device health"; foreground use only, background calls can fail |
| **Chrome built-in AI** | Translator, Language Detector and Summarizer stable since Chrome 138; the Prompt API stable on the web since Chrome 148. Writer, Rewriter and Proofreader in developer trial | The model-backed APIs are desktop only: at least 22 GB free disk, more than 4 GB of VRAM or 16 GB of RAM with 4 cores, and an unmetered connection for the first download. Not on Chrome for Android or iOS yet |

**Chrome's model management has sharp edges.** Its docs say Chrome picks a larger or smaller Gemini Nano variant by
GPU, that the model can be deleted at any time, even mid-session, that Chrome does not automatically re-download it,
that every update is a full new download, and that page scripts can't read the model version. Code that assumes the
model stays put will fail for some users some of the time.

---

## 6. Bring your own model: browser and native runtimes

> **In plain words.** When the platform model doesn't fit, ship your own. In a browser that means WebGPU. In an app it
> means one of a few mature native runtimes.

**WebGPU in browsers, December 2026.** Chrome and Edge since 113 on desktop and 121 on Android; Safari 26 on macOS,
iOS, iPadOS and visionOS; Firefox 141 on Windows and 145 on Apple-silicon Macs. Firefox on Linux and Android was not
yet shipped. Coverage is broad, not universal, so feature-detect and keep a fallback.

| Runtime | Use for | Notes |
|---|---|---|
| WebLLM | LLMs in the browser on WebGPU | OpenAI-compatible API, runs in a Web Worker, caches weights in the Cache API, IndexedDB or OPFS. Its paper reports up to 80% of native speed on the same device |
| Transformers.js (v4, February 2026) | Embeddings, classifiers, small LLMs in JS | New C++ WebGPU runtime built with ONNX Runtime; runs in browsers and Node, Bun, Deno |
| ONNX Runtime Web | Exported ONNX models | Its README still calls the WebGPU backend experimental |
| llama.cpp (GGUF) | Desktop, mobile, servers | The widest format support; k-quants (§4) |
| MLX | Apple silicon | Arrays in unified memory; Apple now ships an adapter to use MLX models from its framework |
| ExecuTorch (1.0, October 2025) | PyTorch models on phones, embedded, desktop | Backends for Core ML, Qualcomm, Arm and more; Meta runs it across its apps |
| LiteRT-LM | Google's LLM runtime for Android, iOS, web, desktop and IoT | NPU support on Android. Google reported Gemma 4 E2B decoding at about 52 tokens/s on a Galaxy S26 Ultra GPU and 56 on an iPhone 17 Pro |

**For a web app.** Run inference in a worker, cache weights so the second visit doesn't download again, show download
progress, and ask before downloading hundreds of megabytes on a metered connection.

---

## 7. Small open models, December 2026

A snapshot, not a ranking. Licences differ, so read each one.

| Model | Sizes | Notes |
|---|---|---|
| Gemma 4 (April 2026) | E2B and E4B edge models, plus larger 26B MoE and 31B dense | Apache 2.0. Edge models take audio, image and video input, 128K context |
| Gemma 3n (June 2025) | E2B, E4B | Built for phones: nested "MatFormer" design, per-layer embeddings off the accelerator |
| Qwen3.5 small (March 2026) | 0.8B, 2B, 4B, 9B | Apache 2.0. Hybrid linear-attention and attention layers; 262K native context; vision |
| Phi-4-mini (2025) | 3.8B | 200K-token vocabulary; strong on maths and code for its size |
| Llama 3.2 (2024) | 1B, 3B, with official quantized versions | Llama licence (§10) |
| SmolLM3 (July 2025) | 3B | Fully published training recipe; 128K context |
| Liquid LFM2.5 (2026) | Including 2.6B | Liquid's own licence |

Pick by your task's eval, then by licence, then by the runtime you need. Small models differ more on your task than
their general benchmark scores suggest.

---

## 8. Hybrid routing between device and cloud

> **In plain words.** Every request goes through a small router: device if possible, cloud if not, and the reason is
> logged.
>
> **Real-world example.** On a new phone, "summarise" runs on device in 300 ms. On an older phone, the same button
> calls the cloud. The user sees the same feature.

```python
def route(task, text, device):
    if task not in LOCAL_TASKS:                 # world knowledge, long reasoning
        return "cloud", "task"
    if not device.model_available():            # unsupported, not downloaded, evicted
        return "cloud", "unavailable"
    if device.token_count(text) > device.context_size * 0.7:
        return "cloud", "too_long"              # or split into chunks
    if device.quota_exhausted():
        return "cloud", "quota"
    return "device", "ok"
```

- **Check availability every time.** Apple and Chrome both expose availability states (Chrome distinguishes
  unavailable, downloadable, downloading and available).
- **Fall back on errors too:** context exceeded, quota reached, model removed mid-session.
- **Keep the feature's contract the same** on both routes: same output schema, validated the same way.
- **Ready-made versions exist.** Firebase AI Logic's web SDK offers modes such as "prefer on device", which falls
  back to a cloud model, including while the device model is still downloading.
- **Log the route and the reason.** It's your only view of how many users actually get the local path.

**Privacy claims follow the route.** "Your data stays on your device" is true only for the device route. Apple's
Private Cloud Compute is a worked example of making the cloud route defensible: its 2024 security design promises
stateless processing, no privileged access for operators, devices that send data only to servers that can prove
which publicly logged software they run, and an IP-hiding relay. If you make a privacy promise, design the fallback
to keep it, or say plainly when it doesn't apply.

---

## 9. Operational realities

| Reality | Consequence | What to do |
|---|---|---|
| **No version pinning.** Apple's staff said on its forums there is no pinning or version API; Chrome scripts can't read the version | Behaviour changes with OS or browser updates | Run evals on each new OS or browser release; Apple points to its evaluation tooling for this |
| **Large downloads.** Chrome needs 22 GB free; Apple Intelligence needs up to 8 GB of storage, up to 14 GB on its newest phones | Some users never get the model | Measure the share of users with a ready model; keep the cloud route |
| **Eviction.** Chrome may delete the model when space runs low, even mid-session | Requests fail partway | Treat "unavailable" as normal, not exceptional |
| **Quotas and foreground rules.** Android's per-app quota; foreground only | Background jobs fail | Run background work in the cloud |
| **Battery and heat.** Sustained generation drains battery and throttles the chip | Slower answers on long tasks | Keep local tasks short; no primary source gave measured battery figures, so measure on target devices |
| **Device spread.** Model-backed APIs need recent, well-equipped devices | Two experiences for one feature | Design both, test both |

---

## 10. Distillation, and the terms that limit it

> **In plain words.** You can train a small model to copy a big one. Check the big model's terms first: most
> commercial APIs forbid using their outputs to build a competing model.
>
> **Real-world example.** A team plans to fine-tune an open 3B model on 100,000 answers from a commercial API and sell
> it as a product. The API's terms forbid exactly that.

**Methods.** Hinton, Vinyals and Dean (2015) trained a student on the teacher's soft probabilities. Kim and Rush (2016)
trained on the teacher's generated sequences ("sequence-level distillation") and reported a student 10× faster than
its teacher with little loss on translation. Fine-tuning a small model on a large model's outputs for one task is the
common modern form.

**Provider-run distillation.** OpenAI has offered tooling to capture a large model's outputs and fine-tune a smaller
one of its own (2024). Amazon Bedrock offers distillation within a model family, and its docs said at the end of 2026
that distillation was not available for Anthropic models there.

**Terms, read on 2026-12-30.**

| Source | What it says |
|---|---|
| OpenAI Terms of Use | You may not use output to develop models that compete with OpenAI. Its business terms allow some internal uses, such as classifiers or embeddings that aren't distributed |
| Anthropic Commercial Terms | Customers may not use the services to build a competing product or service, including to train competing AI models |
| Gemini API terms | You may not use the services to develop models that compete with them |
| Llama 3.1 licence | Outputs may be used to train other models, but a distributed model built that way must start its name with "Llama"; very large licensees need a separate licence |
| Gemma 4, Qwen3.5 small | Apache 2.0 |

Use an open-weight teacher with a licence that allows it, or the provider's own distillation within its family, and
get legal review for anything you ship. Generating and filtering training data more broadly is in
[`43`](43-synthetic-data-for-evaluation-and-training.md).

---

## 11. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Asking a small model for facts | Confident wrong answers | Give it the text (§2) |
| Sizing by parameter count | Out-of-memory on real devices | Weights × bpw + KV + runtime (§3) |
| Assuming the platform model exists | Broken feature for many users | Check availability every time; cloud fallback (§8) |
| One prompt test, at launch | Regressions after OS updates | Evals on each OS or browser release (§9) |
| Downloading a large model without asking | Users on metered data pay for it | Ask, show progress, cache (§6) |
| "Your data never leaves the device" with a silent cloud fallback | A broken privacy promise | Keep the promise on both routes, or state the exception (§8) |
| Distilling from a commercial API into a competing model | A terms violation | Permissive teachers or provider tools (§10) |

---

## 12. Interview questions

**1. Design "summarise this note" for a mobile notes app with a privacy promise.** Device model when available and the
note fits its context; otherwise split, or fall back to a cloud route whose privacy properties you can state. Same
output schema on both routes, validated in code. Log route and reason. Evals per OS release.

**2. Will a 7B model run on this phone?** Work it out: at about 4.5 bits per weight, 7B is about 3.9 GB of weights, plus
KV cache for your context, plus the runtime. Compare with the memory an app can actually use on that phone, not
the phone's total RAM. Consider a 2–4B model or a platform model instead.

**3. Why might the same feature behave differently next month without a code change?** The OS or browser updated the
platform model, and you can't pin it. Run your eval set on each release.

**4. Can we train our own small model on outputs from a commercial API?** Read the terms: OpenAI, Anthropic and Google
forbid using outputs to build competing models. Open-weight teachers with permissive licences, or the provider's own
distillation, are the safe paths. Get legal review.

**5. When is the cloud the better choice even if a device model exists?** World knowledge, long or multi-step reasoning,
inputs beyond the device's context, many tools, background jobs, or when you need a pinned model version.

---

## Sources

Read on 2026-12-30:

- Apple: Foundation Models framework https://developer.apple.com/documentation/foundationmodels ; updates
  https://developer.apple.com/documentation/updates/foundationmodels ; managing the context window
  https://developer.apple.com/documentation/foundationmodels/managing-the-context-window ; Private Cloud Compute from
  the framework https://developer.apple.com/documentation/foundationmodels/adding-server-side-intelligence-with-private-cloud-compute ;
  2025 models https://machinelearning.apple.com/research/apple-foundation-models-2025-updates ; third-generation models
  (2026-06-08) https://machinelearning.apple.com/research/introducing-third-generation-of-apple-foundation-models ;
  Private Cloud Compute security design (2024-06-10) https://security.apple.com/blog/private-cloud-compute/ ; storage
  requirements https://support.apple.com/en-us/121115 ; staff forum answer on versioning
  https://developer.apple.com/forums/thread/833642
- Google: ML Kit GenAI https://developers.google.com/ml-kit/genai ; Chrome built-in AI APIs
  https://developer.chrome.com/docs/ai/built-in-apis ; requirements https://developer.chrome.com/docs/ai/get-started ;
  model management https://developer.chrome.com/docs/ai/understand-built-in-model-management ; Firebase AI Logic hybrid
  https://firebase.google.com/docs/ai-logic/hybrid/web/get-started ; LiteRT-LM https://developers.google.com/edge/litert-lm/overview
  and its benchmark post https://developers.googleblog.com/en/blazing-fast-on-device-genai-with-litert-lm/ ; Gemma 4
  https://blog.google/innovation-and-ai/technology/developers-tools/gemma-4/ ; Gemma 3n
  https://developers.googleblog.com/en/introducing-gemma-3n-developer-guide/
- WebGPU implementation status https://github.com/gpuweb/gpuweb/wiki/Implementation-Status ; WebLLM
  https://github.com/mlc-ai/web-llm and https://arxiv.org/abs/2412.15803 ; Transformers.js v4
  https://huggingface.co/blog/transformersjs-v4 ; ONNX Runtime Web README
  https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/README.md ; MLX https://github.com/ml-explore/mlx ; ExecuTorch 1.0
  https://pytorch.org/blog/introducing-executorch-1-0/ ; llama.cpp k-quants https://github.com/ggml-org/llama.cpp/pull/1684
- Models: Qwen3.5 https://huggingface.co/Qwen/Qwen3.5-4B ; Phi-4-mini https://arxiv.org/abs/2503.01743 ; quantized Llama
  3.2 https://ai.meta.com/blog/meta-llama-quantized-lightweight-models/ ; SmolLM3 https://huggingface.co/blog/smollm3 ;
  LFM2.5 https://liquid.ai/blog/lfm2-5-2-6b ; Artificial Analysis on Qwen3.5 small models
  https://artificialanalysis.ai/pt/articles/qwen3-5-small-models
- Quantization: AWQ https://arxiv.org/abs/2306.00978 ; GPTQ https://arxiv.org/abs/2210.17323 ; MELTing point
  https://arxiv.org/abs/2403.12844
- Distillation: Hinton et al. https://arxiv.org/abs/1503.02531 ; Kim and Rush https://arxiv.org/abs/1606.07947 ; OpenAI
  model distillation https://openai.com/index/api-model-distillation/ ; Amazon Bedrock
  https://docs.aws.amazon.com/bedrock/latest/userguide/prequisites-model-distillation.html
- Terms: OpenAI https://openai.com/policies/terms-of-use/ and https://openai.com/policies/business-terms ; Anthropic
  https://www.anthropic.com/legal/commercial-terms ; Gemini API https://ai.google.dev/gemini-api/terms ; Llama 3.1
  licence https://www.llama.com/llama3_1/license/ (served at dev.meta.ai when read)

Papers were read as abstracts. Memory figures in §3 are worked here from bits per weight. The hallucination figure in
§2 is a third-party benchmark result. Platform limits change with each OS and browser release.
