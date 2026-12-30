# ai-rag — Roadmap & Reading Map

Practice and new theory live here (`ai-rag/`). Most of the *supporting* theory already exists
elsewhere in this repo — vector index internals, OpenTelemetry, metrics storage, cost
attribution, async Python, measurement methodology. This file is the bridge: what to build,
in what order, and which existing document to read alongside each thing.

> **The rung-3 trap applies here too.** Reading about rerankers produces confident-sounding
> knowledge that collapses under one follow-up question. Every chapter in this folder exists
> to unblock a project in §4. If you are reading something that isn't unblocking a build,
> stop and go build.

---

## 1. Scope

The surface layer of RAG — wire an embedding model to a vector store, stuff results into a
prompt — is a two-week ramp and is not what this folder is about. The hard and durable part is
everything underneath:

| Surface layer | What this folder covers |
|---|---|
| "It returns relevant answers" | Golden sets, recall@k regression gates, faithfulness scoring |
| "It works" | OTEL traces per retrieval / rerank / generation / tool call |
| "It costs something" | Per-request, per-tenant, per-model token attribution |
| A framework call | Hybrid retrieval, reranking, index tuning, latency budgets |

The organising principle: **an LLM pipeline is a data system.** Correctness, measurability and
unit cost are engineering properties of it, not afterthoughts — and they are where the
difficulty actually lives.

---

## 2. What changed since 2023

RAG practice from 2023–24 is stale in specific, closable ways:

| 2023 practice | 2026 practice | Where it's covered |
|---|---|---|
| Eyeball the outputs | Golden sets, recall@k / MRR / nDCG, LLM-as-judge with calibration, CI regression gates | `08`, `09` |
| Fixed-size chunks | Semantic, contextual, late chunking; parent-document retrieval | `02` |
| Cosine similarity only | Hybrid BM25 + dense with RRF, cross-encoder reranking | `04` |
| Query goes straight to the index | Rewriting, decomposition, multi-query, HyDE | `05` |
| Stuff everything in the prompt | Context budgeting, compaction, citation, memory | `06` |
| Single-shot retrieve→generate | Agentic multi-hop retrieval, tool calling | `13`, `14` |
| No instrumentation | OTEL GenAI semantic conventions, span per LLM call, trace↔eval linkage | `10` |
| Cost noticed on the invoice | Per-request, per-tenant, per-model token accounting and budgets | `11` |
| "It's slow" | Prompt caching, batching, model routing, streaming, fallback | `12` |
| Stream tokens into a chat bubble | Typed events, resumable runs, agent-drawn UI from a safe catalog | `32`, `33` |
| Voice as a chain of three calls | Full duplex, learned turn detection, history cut at what was heard | `34` |

Long context also changed the calculus — sometimes the answer is *less* RAG, and knowing when
is part of the job (`06`).

---

## 3. Chapter plan

Written as they're needed, not up front. Each one is a build-log with theory attached, which
keeps every claim honest by construction.

**Task sheet:** [`LABS.md`](LABS.md) turns every written chapter and appendices D–H into predict, build, break and measure tasks on a laptop.

| Doc | Topic | Status |
|---|---|---|
| [`00-mental-models.md`](00-mental-models.md) | The retrieval→generation pipeline as a data system; where correctness actually lives | **written** — labs unrun |
| [`01-embeddings-and-representation.md`](01-embeddings-and-representation.md) | Model choice, dimensionality, domain adaptation, multilingual, drift | **written** — labs unrun |
| [`02-chunking-and-document-processing.md`](02-chunking-and-document-processing.md) | Parsing, chunk strategies, contextual/late chunking, parent-doc | **written** — labs unrun |
| [`03-indexing-and-vector-stores.md`](03-indexing-and-vector-stores.md) | How HNSW/IVF/PQ work (with the math), recall and `ef_search` defined, quantization, filtered search, pgvector vs dedicated, interview questions, real-world cases | **written** — labs unrun |
| [`04-retrieval-hybrid-and-reranking.md`](04-retrieval-hybrid-and-reranking.md) | BM25 + dense, RRF fusion, cross-encoder rerankers, latency budget | **written** — labs unrun |
| [`05-query-understanding.md`](05-query-understanding.md) | Rewriting, decomposition, multi-query, HyDE, routing | **written** — labs unrun |
| [`06-context-engineering.md`](06-context-engineering.md) | Window budgeting, compaction, citation, memory, long-context tradeoffs | **written** — labs unrun |
| [`07-generation-and-structured-output.md`](07-generation-and-structured-output.md) | Structured outputs, schema validation, retries, determinism | **written** — labs unrun |
| [`08-evaluation-methodology.md`](08-evaluation-methodology.md) | Golden sets, recall@k / MRR / nDCG, faithfulness, LLM-as-judge calibration, significance | **written** — labs unrun |
| `09-eval-infrastructure-and-ci.md` | Eval as a pipeline: datasets, versioning, regression gates, dashboards | planned |
| `10-llm-observability-and-tracing.md` | OTEL GenAI semconv, span design, trace↔eval linkage, sampling | planned |
| `11-token-accounting-and-cost.md` | Unit economics: cost per answer, session, tenant and feature; the attribution join (usage × trace × eval); showback vs chargeback; forecasting; commitment and batch-lane planning. *Budget enforcement moved to appendix L* (§2's envelope, §4's ceilings) | planned, rescoped |
| `12-serving-latency-and-caching.md` | The serving path: streaming, TTFT and inter-token budgets, concurrency and batching, timeouts and hedging, response and semantic cache placement, warm-up and cold start. *Prompt-caching mechanics stay in `06` §12; the cost arithmetic and cache-TTL break-even are in appendix L §5; routing and fallback in `23` §4–§5* | planned, rescoped |
| `13-agents-and-tool-calling.md` | Tool schemas, multi-hop retrieval, planning, idempotency, failure handling | planned |
| [`14-agent-evaluation.md`](14-agent-evaluation.md) | Trajectory and environment-state grading, pass^k reliability, harness vs model, public benchmark map (τ²-bench, Terminal-Bench, SWE-bench, GAIA, BrowseComp, OSWorld, BFCL), online eval | **written** |
| `15-ingestion-pipelines-and-freshness.md` | Parsing at volume, dedup, incremental index updates, backfill, staleness SLOs | planned |
| `16-multi-tenancy-and-isolation.md` | Data isolation: per-tenant indexes vs one filtered index, noisy neighbours at the index and reranker layer, residency, per-tenant deletion and GDPR, per-tenant eval slices. *Quotas, fairness and the two-ceiling problem are in `23` §6 and appendix L §4* | planned, rescoped |
| [`17-safety-guardrails-and-prompt-injection.md`](17-safety-guardrails-and-prompt-injection.md) | Injection defence, output filtering, PII, tool-call authorization | **written** — labs unrun |
| `18-failure-modes-and-incident-walkthrough.md` | End-to-end: a retrieval regression found, diagnosed, fixed | planned |
| `19-build-vs-buy.md` | Langfuse / LangSmith / Braintrust / Arize / Helicone landscape and when to build | planned |
| [`20-langchain-architecture-and-internals.md`](20-langchain-architecture-and-internals.md) | Runnable protocol, LCEL, retrievers, tools, callbacks, package split, lock-in criticism | **written** |
| [`21-langgraph-deep-dive.md`](21-langgraph-deep-dive.md) | StateGraph, reducers, checkpointing, interrupts, streaming, subgraphs, LangGraph vs Temporal | **written** |
| [`22-agent-orchestration-patterns.md`](22-agent-orchestration-patterns.md) | Workflows vs agents, ReAct / Plan-and-Execute / Reflexion / LATS, multi-agent topologies, failure handling | **written** |
| [`23-multi-llm-model-gateway.md`](23-multi-llm-model-gateway.md) | Provider abstraction, routing, fallback, quotas, cost attribution, gateway caching | **written** |
| [`24-tool-calling-and-enterprise-integration.md`](24-tool-calling-and-enterprise-integration.md) | Tool protocol, registries, authz, idempotency, long-running tools, enterprise wrappers | **written** |
| [`25-memory-and-state-management.md`](25-memory-and-state-management.md) | History, agent state, long-term memory, multi-tenant memory, GDPR deletion | **written** |
| [`26-mcp-and-agent-protocols.md`](26-mcp-and-agent-protocols.md) | MCP in production: primitives, spec revisions through 2026-07-28, transports and scaling, OAuth authorization, registry and gateway | **written** |
| [`27-a2a-and-agent-interoperability.md`](27-a2a-and-agent-interoperability.md) | A2A (Agent Cards, task lifecycle, streaming, push), MCP vs A2A vs AGENTS.md, engineering a remote-agent boundary | **written** |
| [`28-agentic-security-owasp-and-mcp-threats.md`](28-agentic-security-owasp-and-mcp-threats.md) | OWASP Top 10 for Agentic Applications (ASI01–10), MCP tool poisoning / rug-pull / confused deputy, memory poisoning, sandboxing | **written** |
| [`29-agent-identity-and-delegated-authorization.md`](29-agent-identity-and-delegated-authorization.md) | Agent as principal, token exchange and `act` chains, down-scoping, DPoP, CIBA, workload identity, PEP/PDP, audit | **written** |
| [`30-context-engineering-for-agents.md`](30-context-engineering-for-agents.md) | Tool search, writing tools for agents, code execution over tools, sub-agents, Agent Skills, compaction, cache-aware loops | **written** |
| [`31-mcp-tool-design-best-practices.md`](31-mcp-tool-design-best-practices.md) | MCP tool design as an API style guide for agents: REST vs MCP, granularity, names and descriptions, field cookbook (e-mail, display names, BCP 47 languages, phone, dates, money, ids), output design, error taxonomy and messages, idempotency and confirmation, RBAC inside tools, REST wrapping, versioning, tool evals; lab `labs/mcp-tool-design/` | **written** — lab passes |
| [`32-streaming-transports-and-realtime-connections.md`](32-streaming-transports-and-realtime-connections.md) | SSE, WebSocket, WebRTC and WebTransport for AI products: the event contract, proxies, resumable runs, stop vs disconnect, backpressure, provider WebSocket mode, capacity, security; [`labs/streaming-ui/`](labs/streaming-ui/README.md) | **written** |
| [`33-agent-user-interfaces-and-generative-ui.md`](33-agent-user-interfaces-and-generative-ui.md) | Agent UIs: rendering streamed Markdown safely, AG-UI, generative UI (pick, describe or send code), A2UI, MCP Apps, artifacts and canvases, approvals, accessibility | **written** |
| [`34-realtime-voice-agents.md`](34-realtime-voice-agents.md) | Voice agents: pipeline vs speech-to-speech vs full duplex, latency budget, WebRTC and SIP, turn detection, interruption and truncation, evaluation | **written** |
| [`35-browser-and-computer-use-agents.md`](35-browser-and-computer-use-agents.md) | Browser and computer-use agents: API → page tools → structure → pixels, WebMCP, isolation, what the injection numbers really say, making a site work for agents | **written** |
| [`36-agentic-search-and-deep-research.md`](36-agentic-search-and-deep-research.md) | Agentic search after grep-vs-index: find a working set, then explore it; deep research architecture, citation checks, stopping, evaluation | **written** |
| [`37-coding-agents-and-harness-engineering.md`](37-coding-agents-and-harness-engineering.md) | Coding and background agents: instruction files as context not configuration, verification loops and checks the agent can't edit, one sandbox per task, permission prompts vs model reviewers, long unattended runs, parallel agents, reviewing agent PRs, reward hacking, benchmarks and cost per merged PR | **written** |
| [`38-reasoning-models-and-effort-control.md`](38-reasoning-models-and-effort-control.md) | Reasoning models: what thinking costs (output tokens, latency, context, cache), effort and thinking controls by provider, when thinking helps and hurts, choosing a level per route with a sweep, `max_tokens` and long requests, sending reasoning back in tool loops, routing by difficulty, why the reasoning is not an explanation | **written** |
| [`39-inference-engine-internals.md`](39-inference-engine-internals.md) | Inference engines for engineers: prefill vs decode and arithmetic intensity, KV cache bytes, continuous batching and chunked prefill, prefix caching and KV offload, prefill/decode disaggregation and when it pays, cache-aware routing (Inference Extension, llm-d, Dynamo), speculative decoding math and when it hurts, MoE serving, goodput, the December 2026 stack | **written** |
| [`40-ai-regulation-and-governance-for-engineers.md`](40-ai-regulation-and-governance-for-engineers.md) | AI regulation as engineering work: provider vs deployer and the Art. 25 trap, a per-use-case register, the EU AI Act timeline as amended by the July 2026 Omnibus, AI notices and output marking, logs and retention, documentation from the pipeline, usable human oversight, incident deadlines, GPAI duties, NIST, ISO 42001 and EN 18286, US state laws, fines. Not legal advice | **written** |
| [`41-small-and-on-device-models.md`](41-small-and-on-device-models.md) | Small and on-device models: when local wins, what small models can't do, memory arithmetic, quantization formats, platform models (Apple Foundation Models and PCC, Android AICore, Chrome built-in AI), WebGPU and native runtimes, small open models in December 2026, hybrid device/cloud routing, version drift, distillation and the terms that limit it | **written** |
| [`42-proactive-and-scheduled-agents.md`](42-proactive-and-scheduled-agents.md) | Proactive and scheduled agents: what products document (ChatGPT tasks and Pulse, Gemini, Claude Code, Copilot Studio, Codex), triggers, at-least-once runs and run ids, catch-up and overlap policies, local vs cloud runs, when to interrupt (Horvitz, interruption and alert-fatigue research), platform urgency levels and digests, unattended runs with nobody to confirm, cost, evaluating over-proactivity | **written** |
| [`43-synthetic-data-for-evaluation-and-training.md`](43-synthetic-data-for-evaluation-and-training.md) | Synthetic data: generation methods (Self-Instruct to Persona Hub), filtering as the real work, synthetic eval sets and their absolute-score bias, validating against a human sample, decontamination in both directions, model collapse evidence, privacy, provider terms and licences, a runnable pipeline | **written** |
| [`44-agent-payments.md`](44-agent-payments.md) | Agent payments: why agents break card payments, evidence vs credential, person present or not, the landscape with status (AP2, ACP, UCP, x402, MPP, Visa, Mastercard, Stripe, ChatGPT Wallet, EMVCo), scoped credentials, signed agent requests, x402 mechanics, SCA and step-up, liability, a build checklist | **written** |
| [`45-image-and-video-generation-pipelines.md`](45-image-and-video-generation-pipelines.md) | Image and video generation as long GPU jobs: the job model with idempotency, webhooks and a reconciler, provider retirements in 2026 and adapters, queues and fair GPU scheduling, self-hosted diffusion speed levers, storage and signed delivery, moderation and legal duties, provenance in layers (C2PA, watermarks, your own record), cost per kept output | **written** |
| `appendix-a-glossary.md` | | planned |
| `appendix-b-metric-definitions.md` | Every eval and cost metric, with its exact formula | planned |
| `appendix-c-eval-recipe-book.md` | Copy-pasteable eval setups | planned |
| [`appendix-d-doc-processing-benchmarks.md`](appendix-d-doc-processing-benchmarks.md) | Parser, chunker, embedding, vector store benchmarks and best choices by use case | **written** |
| [`appendix-e-deployment-and-compute.md`](appendix-e-deployment-and-compute.md) | Compose vs Kubernetes, model serving, GPU sizing and scheduling, pipeline orchestration, compute cost | **written** |
| [`appendix-f-recall-at-every-layer.md`](appendix-f-recall-at-every-layer.md) | Every "recall" in the pipeline (span survival, token, embedding, ANN, candidate, context, citation, abstention, judge) on one page: what each counts, its answer key, a worked example, and a per-stage leak report | **written** |
| [`appendix-g-ranking-and-answer-metrics.md`](appendix-g-ranking-and-answer-metrics.md) | Precision, hit rate, MRR, MAP, nDCG variants, faithfulness vs correctness, RAGAS names, scores vs metrics, pp vs %, κ — one worked list, every metric computed, and a per-stage cheat sheet | **written** |
| [`appendix-h-graphrag.md`](appendix-h-graphrag.md) | GraphRAG, LazyGraphRAG, LightRAG, HippoRAG, RAPTOR: the two query types top-k can't answer, index-cost arithmetic (~1,000× vs vector), what GraphRAG-Bench shows, ACL leakage through summaries, adoption order | **written** |
| [`appendix-i-langchain-v1-in-practice.md`](appendix-i-langchain-v1-in-practice.md) | LangChain 1.x in practice, read from source: what `create_agent` compiles into, middleware hook order and node-vs-wrapper semantics, the defaults that bite (`recursion_limit=9_999`, retry `on_failure`, summarization `trigger=None`), `ToolStrategy` vs `ProviderStrategy` failure modes, `ToolRuntime` context, best and worst practices, runnable probes | **written** |
| [`appendix-j-production-ai-stack.md`](appendix-j-production-ai-stack.md) | The production AI stack by layer: the usual senior-AI-engineer roadmap mapped to these chapters, the LangGraph package map with internals (checkpoint tables and quadratic growth, MCP adapter sessions, third-party look-alike packages), reference stacks for enterprise RAG, coding agents (edit formats, search, sandbox layers) and the agent backend (double texting, failure modes), eval/observability tools, and frameworks beyond LangChain | **written** |
| [`appendix-k-langgraph-runtime-and-platform-in-practice.md`](appendix-k-langgraph-runtime-and-platform-in-practice.md) | LangGraph runtime and platform in practice, read from source and probed: the Functional API (`@entrypoint`/`@task` replay rules), durability modes under a hard kill, `RetryPolicy` defaults (no retry on `TimeoutError`), timeouts, `CachePolicy`, rate limiting, streaming v2, LangSmith (batching, head sampling, redaction, `evaluate`), Deep Agents backends and sub-agents, the store, MCP adapter interceptors and name collisions | **written** |
| [`appendix-l-control-plane-guardrails-budgets-and-gateways.md`](appendix-l-control-plane-guardrails-budgets-and-gateways.md) | The control plane as one system: the five chokepoints, the request envelope (absolute deadlines, one shared ledger, sub-agent inheritance), admission control and deadline-aware shedding, priority classes mapped to provider service tiers (priority, flex, batch), the 429 contract and the two ceilings, token optimization ordered by payoff with the cache-TTL break-even, guardrail placement and the 2026 managed products, tool governance as a budget control, AI vs MCP vs agentic gateways (Agent Router, agentgateway, ContextForge, Docker MCP Gateway, LiteLLM), and two reference configurations — three engineers and an enterprise | **written** |
| [`appendix-m-how-the-labs-do-it.md`](appendix-m-how-the-labs-do-it.md) | How the labs and the AI products actually do it, read out of shipped systems: the five-rung ladder (window → cache → retrieve → compact → persist) and Claude Projects' hysteretic switch at the boundary; the four paths for a large document; caching compared as priced systems (explicit vs implicit breakpoints, write/read multipliers, TTLs, the break-even, and paged attention / RadixAttention underneath); clearing vs compaction vs memory now that both Anthropic and OpenAI ship all three server-side; prompt compression and the five reasons no provider ships it; product memory (ChatGPT dreaming, Claude entries, Gemini personal context) and the governance surface a B2B buyer asks for; agent-memory frameworks and the LoCoMo benchmark war; the labs' own RAG defaults and Cursor's Merkle-tree index; the inference gateway as a product surface and the two-tier model split; the Anthropic/Cognition orchestration disagreement reconciled as reads-vs-writes; and long context vs retrieval computed rather than argued | **written** |
| [`appendix-n-multimodal-retrieval-and-generation.md`](appendix-n-multimodal-retrieval-and-generation.md) | Multimodal, input and output: the modality ratio that picks your architecture; visual document retrieval (ColPali-style patch grids and MaxSim, the storage arithmetic that kills prototypes, int8 and pooling and two-stage as the mitigations, and why single-vector multimodal is now the first thing to try); the modality gap, measured, and why rank fusion rather than score blending fixes it; tables as a retrieval problem — route aggregates to SQL, index the row and return the table, and why oracle-context table scores are generation scores; audio where the timecode is the citation, keyword recall instead of WER, and transcription-free retrieval's real use cases; video as two pipelines on one timeline; output that isn't text — native speech-to-speech vs the pipeline's inspectable middle, latency budgets, render-vs-rows, and C2PA's metadata-stripping hole; the cost arithmetic per modality; and the pixel-borne injection surface every text guardrail misses | **written** |
| [`appendix-o-training-agents-rlvr-and-the-alternatives.md`](appendix-o-training-agents-rlvr-and-the-alternatives.md) | Training agents, and the five cheaper levers above it: the lever table ordered by cost and by whether the fix survives a model upgrade; RLVR and GRPO mechanically (critic-free, group-relative, and why a group with zero variance teaches nothing); the verifier as the actual product, with its structure and the final-state-not-transcript rule; reward hacking with the documented numbers (~43× when the grader is reachable, 99.4% acceptance at 2.2% correctness) and the detection harness; where RLVR stops working and the verify-at-inference move that cashes in the verifier without training; SFT vs DPO vs RLVR; trajectories, credit assignment and the environment problem; the break-even arithmetic with the re-training term people omit; and the four-arm baseline that ends most training projects | **written** |

**Decision models (Jev, TypeSafe AI, 2026-09).** These are models that return typed, calibrated
probabilities instead of text. They are not a separate chapter. They are covered where they are
useful: guardrail classifier tier and tool-call risk scoring in `17` §7.6, first judge tier in
eval cascades in `08` §11.8, boundary detection and metadata tagging at ingest in `02` §6.5.2,
and relevance filtering after the reranker in `04` §8.3.

**Agentic protocol and runtime layer (2026-10).** MCP (`26`), A2A and interop (`27`), agentic security per the OWASP agentic Top 10 (`28`), agent identity (`29`), context engineering for agent loops (`30`), MCP tool design best practices (`31`), and agent evaluation (`14`).

**2026 additions.** Defense by design against prompt injection (adaptive attacks, the Agents Rule
of Two, the six agent design patterns, CaMeL-style capabilities) in `17` §4.7; agentic search vs
a vector index in `05` §5.6; reasoning rerankers and BRIGHT in `04` §8.4; nugget-based answer
evaluation in `08` §10.9; GraphRAG in appendix H; the LangChain 1.x practice layer (`create_agent`,
middleware, structured output strategies) in appendix I; the whole production stack by layer, with
reference stacks for enterprise RAG, coding agents and agent backends, in appendix J; the LangGraph
runtime controls, Functional API, LangSmith, Deep Agents, store and MCP adapters in practice in appendix K;
the control plane — envelope, admission control, degradation ladder, 429 semantics, token-cost
arithmetic, guardrail products and the AI/MCP/agentic gateway layer — in appendix L; and how the
labs and AI products actually handle large documents, memory, caching, their own RAG, gateways and
agent orchestration — with the evidence graded primary / vendor-published / secondary — in appendix M;
multimodal retrieval and non-text output (visual documents, tables, images, audio, voice, and the
pixel injection surface) in appendix N; and whether to train an agent at all — RLVR, GRPO, the
verifier problem and the five cheaper levers — in appendix O.

**Realtime, interface and research layer (2026-12).** How agents reach people and the web: streaming
and connections (`32`), agent interfaces (`33`), voice (`34`), browser and computer use (`35`), and
agentic search with deep research (`36`).

### Gap map: modern topics not covered yet (2026-12-29)

Found by searching every Markdown file in this repository. "Nothing" means no mention at all. The
order is a judgement: how often the topic comes up in building or interviews, against how much is
already here.

Rows marked **Covered** were filled in on 2026-12-30. Each new chapter was researched against
primary sources read that day, and its Sources section says which ones were read only as abstracts.

| Priority | Topic | What exists today | Why it matters |
|---|---|---|---|
| **1** | **Coding agents, background agents and harness engineering**: repository instructions, verification loops, sandboxes per task, long unattended runs, review of agent-written code | **Covered** in [`37`](37-coding-agents-and-harness-engineering.md) (2026-12-30) | The most used kind of agent, and the harness decides much of the result |
| **1** | **Reasoning models and effort control**: when to pay for thinking, budgets, routing by difficulty, effects on latency and caching | **Covered** in [`38`](38-reasoning-models-and-effort-control.md) (2026-12-30) | It is a cost and latency setting on every request |
| **1** | **Inference engine internals for engineers**: prefill and decode on separate machines, speculative decoding, KV cache offload and routing | **Covered** in [`39`](39-inference-engine-internals.md) (2026-12-30). Planned `12` keeps the API-side serving path | Common in platform interviews |
| **2** | **AI regulation and governance**: EU AI Act, NIST AI RMF, ISO 42001, turned into engineering tasks | **Covered** in [`40`](40-ai-regulation-and-governance-for-engineers.md) (2026-12-30) | Transparency and record-keeping become product requirements |
| **2** | **Small and on-device models**: WebGPU, phones, distillation, choosing local or cloud | **Covered** in [`41`](41-small-and-on-device-models.md) (2026-12-30) | Privacy, offline use and cost |
| **2** | **Proactive and scheduled agents**: triggers, quiet hours, when to interrupt a person | **Covered** in [`42`](42-proactive-and-scheduled-agents.md) (2026-12-30) | Products are moving from "ask" to "it already did it" |
| **2** | **Synthetic data** for evaluation and training: generation, filtering, contamination | **Covered** in [`43`](43-synthetic-data-for-evaluation-and-training.md) (2026-12-30), building on `08` §3.5 | Most teams lack labelled data |
| **3** | **Agent payments**: AP2, x402 and similar protocols | **Covered** in [`44`](44-agent-payments.md) (2026-12-30) | Early. Learn the authorization model first (`29`) |
| **3** | **Image and video generation pipelines**: queues, moderation, provenance marks | **Covered** in [`45`](45-image-and-video-generation-pipelines.md) (2026-12-30) | A different job shape: long GPU jobs, large files |
| **3** | **Sites readable by agents**: `llms.txt`, Markdown versions, crawler policy | **Covered** in [`35` §7.1](35-browser-and-computer-use-agents.md#71-what-automated-visitors-read-robotstxt-markdown-llmstxt) (2026-12-30) | Small topic, unclear benefit |
| **Watch** | Diffusion language models, world models | Nothing | Research. Nothing to build on yet for this repository's reader |

**Rescope note (2026-10).** Appendix L absorbed the control-plane half of three planned chapters,
so `11`, `12` and `16` were narrowed to what is left and is still worth its own page: unit
economics and chargeback (`11`), the serving path and cache placement (`12`), and data isolation
per tenant (`16`). Existing cross-references to `12` for caching still hold — it keeps caching as
a serving-layer concern and delegates the prompt-cache mechanics to `06` §12.

---

## 4. Cross-reference map — theory already in this repo

**Do not rewrite any of this here.** Read it in place, then write only the AI-specific delta.
Roughly 60% of the depth this roadmap needs already exists in other folders.

### Retrieval & indexing → `../databases/`

| Need | Read |
|---|---|
| HNSW internals — graph construction, `M` / `efConstruction` / `efSearch`, recall-vs-latency | `../databases/11-hnsw-vector-search-internals.md` |
| Vector search broadly — IVF, PQ, quantization, ANN tradeoffs | `../databases/11-vector-search-internals.md` |
| Index structures generally — B-tree, inverted, bitmap; why an index is a tradeoff not a win | `../databases/06-indexing-internals.md` |
| Scans, selectivity, access-method choice — the theory under hybrid retrieval | `../databases/03-access-methods-and-table-scans.md` |
| Columnar formats & encoding — for eval datasets and trace storage in Parquet | `../databases/02-data-storage-formats-and-encoding.md` |
| Query engine internals — pushdown, joins; needed for filtered vector search | `../databases/04-query-engine-internals.md` |
| DuckDB / chDB in-process OLAP — the right tool for eval-result and cost analytics | `../databases/21-in-process-olap-duckdb-chdb.md` |
| OLAP fundamentals — for the cost/usage aggregation layer | `../databases/08-olap-databases.md` |
| SQL performance — for the query layer over eval and cost data | `../databases/15-sql-performance-deep-dive.md` |
| Storage engine + WAL — if a project persists its own index | `../databases/01-storage-engine-fundamentals.md`, `../databases/14-write-ahead-log-internals.md` |
| Replication — when the index shards | `../databases/12-replication-and-distributed-storage.md` |

### Observability & tracing → `../sre-observability/`

| Need | Read |
|---|---|
| **LLM & AI observability — the single most on-target document in the repo** | `../sre-observability/26-llm-and-ai-observability.md` |
| OpenTelemetry deep dive — the substrate for all LLM tracing | `../sre-observability/02-opentelemetry-deep-dive.md` |
| Instrumentation practice | `../sre-observability/03-instrumentation.md` |
| Trace storage — where spans go and what that costs | `../sre-observability/08-traces-storage.md` |
| Metrics storage — for token/latency/quality time series | `../sre-observability/06-metrics-storage.md` |
| Query layer — serving the dashboards over all of it | `../sre-observability/10-query-layer.md` |
| Semantic conventions governance — directly applicable to GenAI semconv | `../sre-observability/34-schema-and-semantic-conventions-governance.md` |
| Cardinality & cost — per-tenant/per-model labels explode fast | `../sre-observability/18-cardinality-and-cost.md` |
| FinOps for observability — the cost-attribution pattern, reused for tokens | `../sre-observability/31-finops-for-observability.md` |
| Telemetry lakehouse — where eval + trace + cost data lands for analysis | `../sre-observability/35-telemetry-lakehouse.md` |
| Pipeline reliability — the ingestion side must not lose data | `../sre-observability/28-telemetry-pipeline-reliability.md` |
| Python observability | `../sre-observability/42-python-observability.md` |
| Alerting & SLOs — for retrieval-quality SLOs, which almost nobody defines | `../sre-observability/12-alerting.md`, `../sre-observability/13-slo-engineering.md` |
| Multi-tenancy in telemetry | `../sre-observability/19-multi-tenancy.md` |

### Inference & GPU economics → `../gpu-observability/`

Relevant only for self-hosted inference; skip for API-based work.

| Need | Read |
|---|---|
| LLM inference observability — TTFT, ITL, batching, queueing | `../gpu-observability/14-llm-inference-observability.md` |
| Capacity planning & cost optimization | `../gpu-observability/12-capacity-planning-and-cost-optimization.md` |
| Allocation vs utilization semantics | `../gpu-observability/05-gpu-allocation-and-utilization-efficiency.md` |
| Prometheus metric design & cardinality | `../gpu-observability/08-prometheus-metrics-design-and-cardinality.md` |
| Telemetry lakehouse + SQL analytics | `../gpu-observability/17-telemetry-lakehouse-and-sql-analytics.md` |
| Multi-tenant GPU observability | `../gpu-observability/13-multi-tenant-gpu-observability.md` |

### Engineering craft → `../python-mastery/`

| Need | Read |
|---|---|
| **Measurement methodology — the rigour that makes eval numbers defensible** | `../python-mastery/31-measurement-methodology.md` |
| Testing strategy — evals are tests; this is how they're structured | `../python-mastery/43-testing-strategy.md` |
| asyncio internals — every LLM pipeline is I/O-bound and concurrent | `../python-mastery/28-asyncio-internals.md` |
| Async patterns and pitfalls — bounded concurrency, backpressure, cancellation | `../python-mastery/29-async-patterns-and-pitfalls.md` |
| Concurrency correctness | `../python-mastery/30-concurrency-correctness.md` |
| Profiling — when the pipeline is slow and it isn't the model | `../python-mastery/32-profiling.md` |

`31-measurement-methodology.md` is the highest-leverage file in the repo for this track. Eval
credibility *is* measurement methodology: an accuracy number you cannot explain the derivation
of is worth less than no number at all.

### Distribution & deployment

| Need | Read |
|---|---|
| Distributed systems foundations — for a sharded/replicated index | `../distributed-systems/README.md` |
| Failure detection & leader election | `../databases/16-failure-detection-and-leader-election.md` |
| Working reference implementations | `../databases/failure_detection_phi_accrual.py`, `../databases/failure_detection_gossip.py` |
| Scale-tiered service patterns to imitate | `../implementation/distributed-counter/`, `../implementation/fastapi-rbac/` |
| Deployment, when it's time | `../k8s-learn/README.md` (Track A only — do not detour into Track C) |
| **The RAG-specific deployment delta — written, so read it before the two rows above** | [`appendix-e-deployment-and-compute.md`](appendix-e-deployment-and-compute.md) (§15 maps every substrate doc worth reading, so you enter `../kubernetes/` with a question rather than a reading list) |

---

## 5. Project ladder

Build-driven. Each project defines what to read next; nothing is read speculatively.

### P0 — Eval harness *(do this first)*

A golden query set over a real corpus, with recall@k, MRR, nDCG, and a faithfulness check.
Versioned datasets, results in DuckDB, a regression gate that fails CI when retrieval quality
drops.

*Why first:* every later project needs it to prove anything at all. Without it, each
subsequent change is a guess. It is also the part of the stack most people skip, which is why
most RAG systems cannot answer "did that change help?"

Reads: [`08-evaluation-methodology.md`](08-evaluation-methodology.md) (written — it *is* the spec for
this project; §19's labs are P0's task list), `../python-mastery/31-measurement-methodology.md`,
`../python-mastery/43-testing-strategy.md`, `../databases/21-in-process-olap-duckdb-chdb.md`.

### P1 — Retrieval service

Hybrid BM25 + dense with RRF fusion and a cross-encoder reranker, behind an API. Every change
benchmarked against P0. Keep a written log of what moved the numbers and what didn't — the
negative results are the valuable half.

Reads: `../databases/11-hnsw-vector-search-internals.md`, `../databases/06-indexing-internals.md`,
`../databases/03-access-methods-and-table-scans.md`.

### P2 — Traced and costed

OTEL instrumentation of P1: span per retrieval / rerank / generation / tool call, GenAI
semantic conventions, token counts as metrics, per-tenant and per-model cost attribution, a
dashboard showing quality and cost on the same screen.

*Why it matters:* quality and cost are a single tradeoff surface, and almost no RAG system
exposes both. This is the layer that turns a demo into something operable.

Reads: `../sre-observability/26-llm-and-ai-observability.md`, `../sre-observability/02-opentelemetry-deep-dive.md`,
`../sre-observability/31-finops-for-observability.md`, `../sre-observability/18-cardinality-and-cost.md`.

### P3 — Agentic retrieval

One agent with real tool calls, multi-hop retrieval, retries, structured failure handling —
plus a trajectory eval suite measuring task success, tool-call correctness, and cost per
resolved task. Keep it small and make it *reliable*, not impressive.

Reads: `../python-mastery/29-async-patterns-and-pitfalls.md`, `../python-mastery/30-concurrency-correctness.md`.

### P4 — Flagship: retrieval & eval data platform

P0–P3 assembled into a substrate other engineers could build on: multi-tenant ingestion →
incremental indexing → serving → measurement → cost attribution. Sharded and replicated once
single-node works.

*Why one flagship rather than five small projects:* only a flagship survives follow-up
questions. Small projects demonstrate that you can follow a tutorial; a system with tenants,
failure modes and a cost model demonstrates that you can design one.

Reads: the distributed and storage rows in §4, pulled in as each becomes load-bearing.

---

## 6. Rung ledger

Each artifact sits on exactly one rung, and each rung gets its own verb. Blurring them is the
only thing here that would make a claim dishonest.

| Artifact | Rung | How to describe it |
|---|---|---|
| P0–P4 code | **2 — implemented** | "A project I built." No caveat needed. |
| Numbers produced *by* P0 | **1 — measured** | Always state the dataset, its size, and what counted as a hit. |
| Docs in this folder | **3 — studied**, unless written as build-logs | Build-logs — "here's what I built and what the numbers did" — are rung 2 by construction |

Any accuracy or latency figure you quote must come with a one-sentence account of how it was
measured. If that sentence doesn't exist, cut the number.

---

## 7. Deliberately out of scope

Named so they don't creep in:

- **Fine-tuning, LoRA, RLHF** — a different job family. Learn the *decision boundary* (when
  fine-tuning beats retrieval) in `01`; skip the practice.
- **Training infrastructure, distributed training** — requires cluster access this roadmap
  assumes you don't have.
- **CUDA, kernels, quantization implementation** — adjacent-sounding, entirely different skill
  set.
- **Model architecture and research** — not the job this folder trains for.
- **`../kubernetes/` beyond deployment basics** — 46 files at ~130KB each, the most expensive
  directory in the repo and the least load-bearing here. If it becomes relevant, enter via
  `../k8s-learn/controller-tasks.md` and `operator-tasks.md` only.
