# 45 — Image and video generation pipelines

> **Prerequisites:** [`appendix-n-multimodal-retrieval-and-generation.md`](appendix-n-multimodal-retrieval-and-generation.md)
> §6 (output that isn't text, and §6.5 on C2PA), [`40-ai-regulation-and-governance-for-engineers.md`](40-ai-regulation-and-governance-for-engineers.md)
> §5 (marking duties). Useful: [`../solutions/youtube-design.md`](../solutions/youtube-design.md) (storage and delivery
> of large media), [`appendix-e-deployment-and-compute.md`](appendix-e-deployment-and-compute.md) §7 (GPU scheduling),
> [`32-streaming-transports-and-realtime-connections.md`](32-streaming-transports-and-realtime-connections.md)
> (progress events).
>
> **THESIS:** Generating an image or a video is a long GPU job that produces a large file, not a chat request. Treat it
> like one: a job record with states, a queue with fairness and priorities, outputs copied into your own storage the
> moment they exist, moderation before and after generation, and provenance attached in layers because one layer will
> be stripped. Put an adapter in front of the providers, because the models you call today will be retired.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Why this is a different job shape](#1-why-this-is-a-different-job-shape)
2. [The job model](#2-the-job-model)
3. [Providers change under you](#3-providers-change-under-you)
4. [Queues, fairness and GPU scheduling](#4-queues-fairness-and-gpu-scheduling)
5. [Self-hosted serving: where the time goes](#5-self-hosted-serving-where-the-time-goes)
6. [Storing and delivering outputs](#6-storing-and-delivering-outputs)
7. [Moderation and legal duties](#7-moderation-and-legal-duties)
8. [Provenance in layers](#8-provenance-in-layers)
9. [Cost per job](#9-cost-per-job)
10. [Anti-patterns](#10-anti-patterns)
11. [Interview questions](#11-interview-questions)
12. [Sources](#sources)

---

## Start here — the whole chapter in plain words

**The problem.** A marketing tool lets users generate product videos. The first version calls a provider's API from
the web request and waits. Requests time out after 60 seconds while videos take two minutes. Users press "Generate"
again, paying twice. The provider's download link expires overnight, so last week's videos are gone. One customer
queues 500 videos and everyone else waits an hour. And when the provider retires the model, the whole feature stops.

**What to do.**

1. Make every generation a job with an id and states, even if the provider offers a synchronous call (§2).
2. Put your own adapter between your job and each provider, so you can switch models (§3).
3. Schedule jobs with per-customer limits and priorities, so one customer can't block the rest (§4).
4. Copy each output into your own storage as soon as it's ready, and serve it with short-lived signed URLs (§6).
5. Check the prompt before generating and the output after, and keep the reporting duties in mind (§7).
6. Attach provenance as metadata *and* as a watermark, and keep your own record (§8).

### Terms used in this chapter

| Term | Meaning |
|---|---|
| **Diffusion model** | A model that turns noise into an image or video over many denoising steps |
| **Step** | One denoising pass; fewer steps means faster generation |
| **Distilled model** | A model trained to produce good results in a few steps (often 1–4) |
| **Job** | One generation request, tracked from queued to finished |
| **Webhook** | A callback the provider sends when the job changes state |
| **Signed URL** | A link that grants access to one file for a limited time |
| **C2PA** | The standard for signed provenance metadata ("Content Credentials") in media files |
| **Invisible watermark** | A signal hidden in the pixels or audio, such as Google's SynthID |

---

## 1. Why this is a different job shape

> **In plain words.** A text request takes seconds and returns kilobytes. A video job takes minutes on a GPU and
> returns tens or hundreds of megabytes.

| | Chat or RAG request | Image or video generation |
|---|---|---|
| Duration | Seconds | Seconds for images, minutes for video |
| Output | Kilobytes of text, streamed | Megabytes to hundreds of megabytes, delivered at the end |
| Retries | Cheap | Expensive: each retry is a full GPU job and a new charge |
| Moderation | Text in, text out | Prompt, input images, and every output frame |
| Provenance | Rarely required | Required in some places (§8) |
| Partial results | Tokens stream | A few providers send preview images; most send nothing until done |

So the patterns come from batch and media systems: job queues, object storage and CDNs, more than from chat APIs.

---

## 2. The job model

> **In plain words.** Your API returns a job id at once. The client follows the job's progress. The result appears
> when it's ready.

Providers converge on the same shape. OpenAI's video API (shut down in September 2026, but well documented) used
`queued`, `in_progress`, `completed` and `failed`, with a progress percentage, polling, and completion webhooks.
Runway's tasks are `PENDING`, `THROTTLED`, `RUNNING` (with progress), `SUCCEEDED`, `FAILED` and `CANCELLED`. Black
Forest Labs returns a polling URL or calls a webhook. Replicate offers a short synchronous wait (60 seconds by
default) or an asynchronous prediction id.

**Your own job record.**

```json
{
  "job_id": "gen_01J...",
  "tenant_id": "acme",
  "idempotency_key": "client-supplied",
  "kind": "video", "priority": "interactive",
  "provider": "provider-name", "provider_model": "model-id", "provider_job_id": "...",
  "status": "running",                 // queued | throttled | running | succeeded | failed | cancelled
  "progress": 0.42,
  "moderation": {"prompt": "pass", "output": null},
  "output": null,                      // set to your own storage key, never the provider's URL
  "cost_estimate_usd": 0.70,
  "created_at": "...", "updated_at": "..."
}
```

**Rules.**

- **Idempotency key from the client.** A second press of "Generate" returns the existing job instead of paying again.
- **Map provider states onto yours.** Each provider names states differently; your clients should see one set.
- **Webhooks plus a reconciler.** Replicate's docs say identical webhooks can be sent more than once and may arrive out
  of order, and to ignore events after a terminal one. Handle them idempotently, and run a sweeper that polls jobs
  stuck in a non-final state, in case a webhook never comes.
- **Poll politely when you must.** OpenAI's video guide advised polling every 10–20 seconds with backoff.
- **Push progress to the client** over server-sent events or a WebSocket, instead of having browsers poll your API
  ([`32`](32-streaming-transports-and-realtime-connections.md)).
- **Cancel means stop paying.** Pass cancellation to the provider where it supports it, and record what was charged.

---

## 3. Providers change under you

> **In plain words.** In 2026 several major image and video APIs were shut down within months of each other. Assume
> the model you use today has an end date.

From the providers' own deprecation pages, read on 2026-12-30:

| Provider | What happened in 2026 |
|---|---|
| OpenAI | The Videos API and its Sora 2 models: notice in March, shut down 24 September, with no one-to-one replacement. `gpt-image-1` shut down in October, `gpt-image-1.5` in December; `gpt-image-2` is due to shut down in February 2027, with 2.6 models as the replacement |
| Google (Gemini API) | Imagen 4 shut down in August; the Veo 3.1 previews in October. The video docs now point to a Gemini "Omni Flash" model. Veo is still sold through Vertex AI and resellers |
| Midjourney | Still no public API; its community guidelines prohibit automating the service |

**Design for it.**

- **An adapter per provider** behind one internal interface: submit, status, cancel, fetch result, and the
  provider's limits. The rest of your system never sees provider ids.
- **Store the prompt and parameters with every output,** so you can re-generate on another model when one is retired.
- **Watch the deprecation pages** and run your prompt evals on the replacement before the shutdown date.
- **Don't build product promises on a single model's look.** Customers notice when the style changes.

---

## 4. Queues, fairness and GPU scheduling

> **In plain words.** GPU time is the scarce resource. Decide who gets it, in what order, and what happens when one
> customer asks for a lot.

**Hosted providers** limit you too: Black Forest Labs documents a maximum of 24 concurrent requests on most endpoints,
OpenAI's image models have images-per-minute limits per tier, and Runway shows a `THROTTLED` state. So you need your
own queue in front of them either way.

| Mechanism | Purpose |
|---|---|
| Per-tenant concurrency limit | One customer's 500 videos don't take all the capacity |
| Priority classes (interactive, batch) | A person waiting gets the next slot; overnight batches fill the gaps |
| Weighted fair queuing across tenants | Paying more buys more share, not all of it |
| Admission control with a cost estimate | Reject or defer jobs that would exceed a tenant's budget before spending ([appendix L](appendix-l-control-plane-guardrails-budgets-and-gateways.md) §3) |
| A batch lane at lower price | Several providers price batch work at about half; route jobs with no one waiting there |

**On your own GPUs (Kubernetes).** Kueue offers priority-based preemption within a queue, borrowing between queues in
a cohort, and fair sharing that preempts from the queues using the most of their share first
([appendix E §7.5](appendix-e-deployment-and-compute.md#75-scheduling)). One caution: preempting a diffusion job
mid-run throws away its completed steps unless you save the intermediate state. Prefer letting short image jobs
finish, and only preempt long video jobs at step boundaries you can resume from.

**Cold starts.** Model weights are large. Modal's example notes about a minute to cold-start an image model. Keep a
warm pool sized for the interactive tier, and let batch work absorb scale-up.

---

## 5. Self-hosted serving: where the time goes

> **In plain words.** Time per image is roughly steps × time per step. Cut the steps first, then make each step faster.

| Lever, cheapest first | What it does | Reported effect |
|---|---|---|
| Few-step distilled models | Train a model to work in 1–4 steps (LCM; adversarial diffusion distillation, the basis of "turbo" models) | LCM: 2–4 steps; ADD: matches its base model at 4 steps, and single-step generation |
| Compile and lower precision | `torch.compile`, CUDA graphs, FP8 | PyTorch's "flux-fast": about 2.5× on Flux on H100; only the FP8 step is lossy |
| Feature caching between steps | Reuse features that barely change from step to step (DeepCache; TeaCache for video) | DeepCache 2.3× on SD 1.5; TeaCache up to 4.41× on a video model, small quality changes |
| Multi-GPU parallelism for one job | Split an image into patches or a video into sequence chunks across GPUs (DistriFusion, PipeFusion, xDiT) | DistriFusion up to 6.1× on 8 A100s for SDXL |
| Memory offloading | Move parts of the model to CPU memory to fit a smaller GPU | Saves memory, costs time; diffusers calls sequential offload "extremely slow" |

**Memory.** The diffusers docs give Flux's transformer as 12.5 billion parameters. On an RTX 4090 with quantized
weights, their benchmark used about 15 GB and about 33 seconds per image (resolution and steps not stated), and
adding `torch.compile` cut the time to about 26 seconds. Video models are larger and more compute-bound, and the same
docs recommend different offloading for them.

**ComfyUI** is a common self-hosted engine for image workflows. Its server queues prompts with `POST /prompt`, returns
a queue position, and streams `progress` and `executing` events over a WebSocket, which maps cleanly onto the job
model in §2.

---

## 6. Storing and delivering outputs

> **In plain words.** The provider's link is temporary. Copy the file to your storage immediately, then hand users
> short-lived signed links through a CDN.

| Provider output link | Documented lifetime |
|---|---|
| Black Forest Labs | 10 minutes; not meant to be served to end users, no CORS |
| Replicate | Inputs and outputs removed after an hour by default |
| OpenAI video API (historical) | Download links valid for at most an hour |
| Runway | Expires within 24–48 hours; Runway says to save outputs to your own storage |

**The delivery path.**

1. On `succeeded`, download to object storage under a key you control, with a content hash.
2. Run output moderation and provenance (§7, §8) before the file is visible to anyone.
3. Serve through a CDN. Use signed URLs for single files, and signed cookies for a set of files such as an HLS
   video's segments (that is the split CloudFront's docs recommend). S3 presigned URLs can last up to seven days
   from the CLI; keep them much shorter for user content.
4. Transcode video for streaming once, and keep the original.
5. Set a retention policy per tenant and delete on request, including derived files and thumbnails
   ([`25`](25-memory-and-state-management.md) has the deletion pattern).

Storage and delivery of large media at scale is the same problem as video platforms solve
([`../solutions/youtube-design.md`](../solutions/youtube-design.md)).

---

## 7. Moderation and legal duties

> **In plain words.** Check the prompt and inputs before you spend GPU time, check the output before anyone sees it,
> and know what you must report and remove.

**The pipeline.**

```
prompt + input images
  → prompt classifier (policy, likeness of real people, minors)
  → generation
  → output classifier (every image; sampled frames for video)
  → hash match against known abuse material
  → provenance (§8)
  → visible to the user
```

| Duty or practice | Source |
|---|---|
| US providers must report apparent child sexual abuse material to NCMEC's CyberTipline as soon as reasonably possible after obtaining actual knowledge; a report is treated as a request to preserve the content for a year. The law does not require scanning | 18 U.S.C. §2258A |
| Hash matching against known material | Tools such as Microsoft's PhotoDNA, free for qualified organisations |
| Covered platforms must remove non-consensual intimate images within 48 hours of a valid request, and make reasonable efforts to remove identical copies | US TAKE IT DOWN Act, enforced from 19 May 2026 (FTC guidance) |
| AI "nudifier" systems and AI-generated child sexual abuse material are prohibited in the EU from 2 December 2026 | AI Act Art. 5, as amended ([`40`](40-ai-regulation-and-governance-for-engineers.md) §2) |
| Industry commitments: screen training data, stress-test models, add provenance, remove "nudify" services | Thorn's Safety by Design principles (2024), signed by major labs |

**Likeness.** Generating real people is the highest-risk feature. OpenAI's Sora app (closed in April 2026) used a
consent model worth copying: only the person decides who may use their likeness, they can revoke it, and they can
see drafts that include them. Without consent controls like these, block real-person likeness by default.

---

## 8. Provenance in layers

> **In plain words.** Metadata is easy to strip. Watermarks are harder to strip but not impossible. Use both, and keep
> your own record so you can still prove what you made.

| Layer | What it is | Survives | Doesn't survive |
|---|---|---|---|
| C2PA manifest (hard binding) | Signed metadata with a hash of the file | Unchanged copies | Re-encoding, screenshots, most social uploads. A Washington Post test in 2025 found all eight platforms it tried stripped it |
| Invisible watermark (soft binding) | A signal in the pixels or audio, such as SynthID or Meta's Video Seal | Resizing, compression, many edits | Determined attacks: researchers removed pixel-level watermarks by regenerating images, and a spectral attack (UnMarker, 2025) cut detection sharply |
| Your own record | A fingerprint or hash of each output, with the manifest, stored server-side | Everything you can still match | Content you can't match back to your records |

C2PA calls the combination of a watermark that points back to a stored manifest "durable content credentials". Its
2026 deployment guidance says re-exports and screenshots can strip embedded credentials, and that a watermark is
meant to survive what strips them.

**Current state, read on 2026-12-30.** The C2PA specification is at version 2.5 (October 2026). Google opened its
SynthID Detector to everyone in English in October 2026, covering content from Google and partners including OpenAI.
Gemini's video model docs say every generated video carries SynthID. OpenAI's provenance docs list C2PA for images and
SynthID for images and audio, and offer a verification endpoint.

**The law.** In the EU, providers of generative systems must mark output in a machine-readable, detectable way from 2
August 2026, and systems already on the market had until 2 December 2026. China requires visible labels plus metadata
labels since September 2025. Details are in [`40` §5](40-ai-regulation-and-governance-for-engineers.md#5-marking-generated-content).

**Your own pipeline is the most likely place a credential dies** ([appendix N §6.5](appendix-n-multimodal-retrieval-and-generation.md#65-provenance-c2pa-and-its-one-big-hole)):
a resize, a transcode or a thumbnail step that drops metadata. If you transform a file, re-sign it or carry the
manifest forward.

---

## 9. Cost per job

> **In plain words.** Price per second of video or per image, plus your own storage, delivery and retries.

Prices from the providers' pricing pages, read on 2026-12-30. They change often.

| Job | Inputs | Cost |
|---|---|---|
| 10 s video, 720p, Google's Omni Flash model | About $0.07 per second (Google's own example: about $0.70) | ≈ $0.70 |
| 10 s video, Runway gen4.5 | 12 credits per second at $0.01 per credit | $1.20 |
| 8 s video with audio, Veo 3.1 through Runway | 40 credits per second | $3.20 |
| 1,000 images at 1K, one Gemini image model, standard vs batch | $0.0336 vs $0.0168 per image | $33.60 vs $16.80 |
| One image on a self-hosted fast model, warm H100 on Modal, full utilisation | 1–2 seconds per image (Modal's example) × $0.001192 per GPU-second | ≈ $0.001–0.002 of GPU time, before cold starts, idle time, storage and egress |

**What the table leaves out.** Retries and rejected outputs (a user who regenerates four times pays four times),
moderation calls, storage for as long as you keep outputs, CDN egress for every view, and, for self-hosting, idle
GPUs, which usually dominate ([appendix E §9.5](appendix-e-deployment-and-compute.md#95-idle-is-the-dominant-cost)).
Measure cost per *kept* output, not per generation.

---

## 10. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Calling the provider inside the web request | Timeouts, double charges on retry | Jobs with idempotency keys (§2) |
| Saving the provider's URL | Broken links within minutes or days | Copy to your storage immediately (§6) |
| One global queue | One customer blocks everyone | Per-tenant limits, priorities, fair share (§4) |
| Provider ids throughout the code | A retirement breaks the product | One adapter per provider (§3) |
| Moderating only the prompt | Harmful outputs from innocent prompts | Check outputs too (§7) |
| Provenance in metadata only | Stripped on first upload | Metadata, watermark and your own record (§8) |
| Transcoding without carrying credentials | You remove your own marks | Re-sign or carry the manifest (§8) |
| Costing per generation | Real cost per kept asset is several times higher | Cost per kept output (§9) |

---

## 11. Interview questions

**1. Design a text-to-video feature for a SaaS product.** Job API with idempotency keys; a queue with per-tenant
limits, interactive and batch priorities and admission control by estimated cost; provider adapters; webhooks plus
a reconciler; outputs copied to object storage, moderated, marked with C2PA and a watermark, recorded by hash, served
by a CDN with short signed URLs; progress over SSE. Metrics: queue wait, success rate, cost per kept video.

**2. A provider is retiring the model you use in 60 days.** Your adapter makes the switch a config change. Run your
prompt evals on the replacement, compare outputs side by side with customers who care about style, and re-check
moderation and provenance behaviour on the new model.

**3. Why isn't C2PA metadata enough to meet a marking requirement?** Most platforms strip it. Add an invisible watermark
that survives common transformations, keep server-side records to match content back, and don't strip it yourself.
Watermarks can still be removed by determined attackers, so treat detection as evidence, not proof.

**4. How do you stop one customer's batch from starving interactive users?** Per-tenant concurrency limits, priority
classes, weighted fair sharing, and a separate batch lane. On your own GPUs, preempt only at resumable points.

**5. What does it cost to serve 10,000 short videos a day?** Per-second price × duration × (1 + regeneration rate),
plus moderation, storage for the retention period and egress per view. Then compare with self-hosting, where idle
GPU time usually decides the answer.

---

## Sources

Read on 2026-12-30:

- OpenAI: deprecations https://developers.openai.com/api/docs/deprecations ; image generation guide
  https://developers.openai.com/api/docs/guides/image-generation ; video generation guide (historical)
  https://developers.openai.com/api/docs/guides/video-generation ; content provenance
  https://developers.openai.com/api/docs/guides/content-provenance ; launching Sora responsibly (2025-09-30)
  https://openai.com/index/launching-sora-responsibly/
- Google: Gemini API video https://ai.google.dev/gemini-api/docs/video ; Omni model docs
  https://ai.google.dev/gemini-api/docs/omni ; deprecations https://ai.google.dev/gemini-api/docs/deprecations ;
  pricing https://aistudio.google.com/docs/pricing ; SynthID Detector (October 2026)
  https://blog.google/innovation-and-ai/models-and-research/google-deepmind/synth-id-ai-content/
- Runway: pricing https://docs.dev.runwayml.com/guides/pricing/ ; outputs https://docs.dev.runwayml.com/assets/outputs/
- Black Forest Labs: integration guidelines https://docs.bfl.ai/api_integration/integration_guidelines ; FLUX 3 video
  (2026-08-04) https://bfl.ai/blog/flux-3-video
- Replicate: predictions https://replicate.com/docs/topics/predictions/create-a-prediction ; data retention
  https://replicate.com/docs/topics/predictions/data-retention ; webhooks
  https://replicate.com/docs/topics/webhooks/receive-webhook
- Midjourney community guidelines:
  https://docs.midjourney.com/hc/en-us/articles/32013696484109-Community-Guidelines
- Self-hosting: ComfyUI server routes https://docs.comfy.org/development/comfyui-server/comms_routes ; diffusers memory
  https://huggingface.co/docs/diffusers/optimization/memory and speed-memory benchmarks
  https://huggingface.co/docs/diffusers/optimization/speed-memory-optims ; PyTorch flux-fast (2025-06-25)
  https://pytorch.org/blog/presenting-flux-fast-making-flux-go-brrr-on-h100s/ ; Modal example
  https://modal.com/docs/examples/flux and pricing https://modal.com/pricing ; Kueue preemption
  https://kueue.sigs.k8s.io/docs/concepts/preemption/
- Papers: LCM https://arxiv.org/abs/2310.04378 ; ADD https://arxiv.org/abs/2311.17042 ; DeepCache
  https://arxiv.org/abs/2312.00858 ; TeaCache https://arxiv.org/abs/2411.19108 ; DistriFusion
  https://arxiv.org/abs/2402.19481 ; PipeFusion https://arxiv.org/abs/2405.14430 ; xDiT https://arxiv.org/abs/2411.01738 ;
  Video Seal https://arxiv.org/abs/2412.09492 ; watermark removal by regeneration https://arxiv.org/abs/2306.01953 ;
  UnMarker https://arxiv.org/abs/2405.08363
- Delivery: S3 presigned URLs https://docs.aws.amazon.com/AmazonS3/latest/userguide/ShareObjectPreSignedURL.html ;
  CloudFront signed URLs vs cookies
  https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-choosing-signed-urls-cookies.html
- Provenance: C2PA 2.5 https://spec.c2pa.org/specifications/specifications/2.5/specs/C2PA_Specification.html ; C2PA
  deployment guidance (2026-07-08)
  https://c2pa.org/wp-content/uploads/sites/33/2026/07/Content-Credentials-Deployment-Guidance.pdf ; report on the
  Washington Post platform test https://incidentdatabase.ai/reports/6301
- Law and safety: 18 U.S.C. §2258A https://www.law.cornell.edu/uscode/text/18/2258A ; FTC on the TAKE IT DOWN Act
  https://www.ftc.gov/business-guidance/resources/complying-take-it-down-act ; PhotoDNA
  https://www.microsoft.com/en-us/photodna ; Thorn's Safety by Design https://www.thorn.org/blog/generative-ai-principles/ ;
  Commission FAQ on the marking code
  https://digital-strategy.ec.europa.eu/en/faqs/code-practice-transparency-ai-generated-content

Papers were read as abstracts. Prices come from vendor pages on the date read; per-image prices for some models
(FLUX, OpenAI's newest image models) were not published in a form that could be checked, so they are left out. The
Washington Post test is cited through a secondary report.
