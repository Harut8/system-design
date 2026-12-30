# 40 — AI regulation and governance, turned into engineering tasks

> **Prerequisites:** [`17-safety-guardrails-and-prompt-injection.md`](17-safety-guardrails-and-prompt-injection.md) §10
> (content policies and the regulation table), [`25-memory-and-state-management.md`](25-memory-and-state-management.md)
> (GDPR deletion). Useful: [`appendix-n-multimodal-retrieval-and-generation.md`](appendix-n-multimodal-retrieval-and-generation.md)
> §6.5 (C2PA), [`08-evaluation-methodology.md`](08-evaluation-methodology.md) (evals as evidence),
> [`29-agent-identity-and-delegated-authorization.md`](29-agent-identity-and-delegated-authorization.md) (audit).
>
> **THESIS:** For an engineer, AI law mostly turns into five things you already know how to build: a register of what
> each AI feature does, logs you can keep and find, documentation generated from the pipeline, a notice and a label
> in the product, and an incident process with deadlines. Decide your role and risk class *per use case*, not per
> model, because the same API call can be minimal-risk in one feature and high-risk in another.
>
> **Not legal advice.** This chapter tells you what to build and what to ask. Your lawyer decides what applies to you.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Your role decides your duties](#1-your-role-decides-your-duties)
2. [Classify each use case](#2-classify-each-use-case)
3. [The EU timeline, as amended in July 2026](#3-the-eu-timeline-as-amended-in-july-2026)
4. [Telling people they are dealing with AI](#4-telling-people-they-are-dealing-with-ai)
5. [Marking generated content](#5-marking-generated-content)
6. [Logs and how long to keep them](#6-logs-and-how-long-to-keep-them)
7. [Documentation generated from the pipeline](#7-documentation-generated-from-the-pipeline)
8. [Human oversight you can actually use](#8-human-oversight-you-can-actually-use)
9. [Incidents have deadlines](#9-incidents-have-deadlines)
10. [If you train or heavily modify models](#10-if-you-train-or-heavily-modify-models)
11. [Frameworks: NIST, ISO and the first EU standard](#11-frameworks-nist-iso-and-the-first-eu-standard)
12. [The United States and elsewhere](#12-the-united-states-and-elsewhere)
13. [Fines](#13-fines)
14. [Anti-patterns](#14-anti-patterns)
15. [Interview questions](#15-interview-questions)
16. [Sources](#sources)

---

## Start here — the whole chapter in plain words

**The problem.** Your company ships three AI features: a support chatbot, an image generator for marketing, and a
tool that ranks job applicants for recruiters. Legal asks engineering, "Are we compliant with the AI Act?" Nobody
knows what that means in code.

**What it means, per feature.**

| Feature | EU risk class | What engineering builds |
|---|---|---|
| Support chatbot | Transparency | A notice that the user is talking to an AI (§4) |
| Image generator | Transparency | Machine-readable marking on every image (§5) |
| Applicant ranking | **High risk** (employment) | Logs kept at least six months, technical documentation, human oversight, risk management, an incident process (§6–§9), from December 2027 |

**What to do.**

1. Keep a register of every AI feature: what it is for, your role, its risk class, and why (§1, §2).
2. Build the user notice and the output marking now. In the EU they apply already (§3–§5).
3. Design logs so they can be kept for at least six months and still respect data-protection law (§6).
4. Generate technical documentation from your pipeline, so it stays true (§7).
5. Add an "AI incident" class to your on-call process, with the legal reporting deadlines (§9).

### Terms used in this chapter

| Term | Meaning |
|---|---|
| **AI Act** | Regulation (EU) 2024/1689, the EU's AI law |
| **Digital Omnibus on AI** | Regulation (EU) 2026/1744, which amended the AI Act's timeline and some duties, in force 27 July 2026 |
| **Provider** | Whoever develops an AI system or model and puts it on the market under its own name |
| **Deployer** | Whoever uses an AI system under its authority, for example a company using a vendor's tool |
| **GPAI model** | General-purpose AI model: a foundation model that can do many tasks |
| **High-risk system** | A use listed in the Act's Annex III (such as hiring or credit) or a safety component of a regulated product (Annex I) |
| **Harmonised standard** | A European standard that, once referenced, gives a presumption of meeting the matching legal duty |

---

## 1. Your role decides your duties

> **In plain words.** Using a model is not the same as providing one. But putting your name on a system, changing it
> substantially, or using it for a high-risk purpose can make you the provider.
>
> **Real-world example.** A startup calls a general-purpose model's API and sells the result as "AI interview
> screening". It did not train any model. Under the AI Act it is the provider of a high-risk system.

| You | Typical role | Why |
|---|---|---|
| Train and release a foundation model | GPAI model provider | Art. 53 duties (§10) |
| Build a product on a model API and sell it | Provider of that AI system | It is your system, under your name |
| Use a vendor's AI tool inside your company | Deployer | Fewer duties, but not none (§6, §8) |
| Rebrand, substantially modify, or repurpose a system into a high-risk use | **You become the provider** | Article 25 |
| Fine-tune a GPAI model with more than a third of its original training compute | Provider of a GPAI model | Commission's GPAI guidelines (July 2025) |

Article 25 is the one that surprises teams: building a high-risk feature on top of a general-purpose model makes
you responsible for that feature as its provider, whoever made the model.

---

## 2. Classify each use case

> **In plain words.** Risk class belongs to the use, not the model. The same model can sit in a minimal-risk feature
> and a high-risk one.

| EU class | Examples | Duties in short |
|---|---|---|
| **Prohibited** (Art. 5) | Manipulation causing significant harm, exploiting vulnerabilities, social scoring, untargeted scraping for face databases, emotion recognition at work or school, and since 2 December 2026, AI "nudifiers" and AI-generated child sexual abuse material | Don't build it |
| **High risk** (Annex III, Annex I) | Biometrics, critical infrastructure, education, employment (for example filtering job applications), access to essential services (credit scoring, insurance pricing), law enforcement, migration, justice and elections | Risk management, data governance, logs, documentation, human oversight, accuracy and robustness, registration, conformity assessment |
| **Transparency** (Art. 50) | Chatbots, generated or manipulated content, emotion recognition and biometric categorisation, deepfakes | Notices and labels (§4, §5) |
| **Minimal** | Spam filters, code completion, internal search | None specific to the Act. General law still applies |

**The register.** One row per AI feature, kept in the repository or a governance tool:

| Field | Example |
|---|---|
| Feature and intended purpose | "Ranks applicants for recruiter review" |
| Model and version, provider | The vendor model id, your system version |
| Our role | Provider of the AI system |
| Risk class and reason | High risk: Annex III, employment |
| Users and affected people | Recruiters; applicants |
| Owner | A named team |
| Last reviewed, and trigger for review | On any change of purpose, model or audience |

If you decide a system in an Annex III area is *not* high risk under Art. 6(3) (for example because it only does
a narrow preparatory task), you still have to document that reasoning and register it. The Commission's guidelines on
high-risk classification were still in draft when this chapter was written.

---

## 3. The EU timeline, as amended in July 2026

> **In plain words.** The Omnibus moved the high-risk deadlines back. It did not move the transparency rules.
>
> **Real-world example.** A team reads early-2026 articles saying "the AI Act applies in August 2026" and plans for
> high-risk duties then. They now apply from December 2027. Meanwhile the chatbot notice they ignored has applied
> since August 2026.

From the Commission's consolidated text of the AI Act as of 27 July 2026, read on 2026-12-30:

| Date | What applies |
|---|---|
| 2 Feb 2025 | Prohibited practices; AI literacy |
| 2 Aug 2025 | GPAI model obligations; governance |
| 2 Aug 2026 | General application, including **Art. 50 transparency**; the Commission's enforcement powers over GPAI providers |
| 2 Dec 2026 | New prohibitions (nudifiers, AI-generated CSAM). Machine-readable marking (Art. 50(2)) for generative systems already on the market before 2 Aug 2026 |
| 2 Aug 2027 | GPAI models placed on the market before 2 Aug 2025 must comply |
| **2 Dec 2027** | **High-risk systems in Annex III** |
| 2 Aug 2028 | High-risk systems in Annex I (safety components of regulated products) |

The Omnibus also softened the AI-literacy duty (providers and deployers must take measures to *support* AI literacy,
without guaranteeing any level), allowed limited processing of sensitive personal data for bias detection in
high-risk systems, and extended some relief for small companies to small mid-caps. A separate "Digital Omnibus" on
data and GDPR was still being negotiated at the end of 2026.

---

## 4. Telling people they are dealing with AI

> **In plain words.** If a person talks to your AI, tell them, unless it is obvious. Do it in your code, not in the
> model's prompt.

| Rule | Where |
|---|---|
| Systems that interact directly with people must inform them they are interacting with AI | EU Art. 50(1), from 2 Aug 2026 |
| Deployers of high-risk decision systems must tell the people affected | EU Art. 26(11), with the high-risk dates |
| Customer-service chatbots of large businesses may not pose as human, and must offer a human | California AB 1609 (2026), per law-firm summaries |
| Government agencies and health-care providers must disclose AI interaction | Texas TRAIGA, in effect since 1 Jan 2026 |
| Users must be told in advance when generative or high-impact AI is used | South Korea's AI Basic Act, in effect since 22 Jan 2026 |

**Build it as a feature, not a sentence in the system prompt.** A model can be talked out of saying it is an AI. The
notice belongs in the UI, the greeting your voice agent plays from a recording, or the first message your code sends
([`17`](17-safety-guardrails-and-prompt-injection.md) §10.3 has the same rule for disclaimers;
[`34`](34-realtime-voice-agents.md) covers voice). Log that it was shown.

---

## 5. Marking generated content

> **In plain words.** Content your system generates should carry a machine-readable mark saying so. A label people
> can see is a separate duty for deepfakes and some public-interest text.

| Duty | Who | What |
|---|---|---|
| Machine-readable marking of synthetic audio, image, video and text | EU providers of generative systems (Art. 50(2)) | Marked and detectable as AI-generated; not required for assistive editing |
| Visible labels on deepfakes and on AI text published on matters of public interest without human editorial control | EU deployers (Art. 50(4)) | Clear and perceivable labels |
| Latent disclosures (provider, version, time, an id) in images, video and audio, and a verification tool | California AI Transparency Act, operative 2 Aug 2026, amended by SB 1000 in September 2026 | Per law-firm summaries: SB 1000 removed the user threshold and the mandatory visible label |
| Explicit and implicit labels | China's labelling measures, since 1 Sep 2025 | Visible notices plus metadata |

The Commission published a voluntary code of practice on marking and labelling in June 2026 and guidelines on
Art. 50 in July 2026. In practice, marking means C2PA Content Credentials plus an invisible watermark, because
metadata alone is stripped by most re-encoding. The mechanics, and why your own resize pipeline is the most likely
place a credential dies, are in [appendix N §6.5](appendix-n-multimodal-retrieval-and-generation.md#65-provenance-c2pa-and-its-one-big-hole)
and [`45` §8](45-image-and-video-generation-pipelines.md#8-provenance-in-layers).

---

## 6. Logs and how long to keep them

> **In plain words.** High-risk systems must log events automatically, and both provider and deployer keep those
> logs for at least six months. Data-protection law still limits what you keep and for how long.

| Rule | Text |
|---|---|
| Automatic logging | High-risk systems must technically allow automatic recording of events over their lifetime (Art. 12) |
| Provider retention | At least six months, unless other law says otherwise, in particular data-protection law (Art. 19) |
| Deployer retention | At least six months, for logs under its control (Art. 26(6)) |
| Documentation retention | Ten years after the system is placed on the market (Art. 18) |
| Colorado ADMT law (SB 26-189) | Compliance records kept three years, duties from 1 Jan 2027 |

**What a useful event looks like.**

```json
{
  "event_id": "evt_01J...",
  "ts": "2026-12-30T10:41:07Z",
  "system": "applicant-ranker", "system_version": "2.4.1",
  "model": "vendor-model-id", "model_version": "pinned-version",
  "input_ref": "s3://inputs/2026/12/30/evt_01J....json",
  "output": {"rank": 4, "score": 0.71},
  "reviewer": "user_8812", "decision": "advanced", "override": false,
  "retention_class": "ai-act-high-risk-6m"
}
```

- **Store references to large or personal inputs**, not copies inside every log line. Then a deletion request
  deletes one object, and the log stays useful ([`25`](25-memory-and-state-management.md)).
- **Make logs tamper-evident** (append-only storage, hashes), because their value is as evidence.
- **Give each record a retention class** so different rules (six months, three years, GDPR minimisation) are
  enforced by the storage layer, not by memory.
- **Reuse your tracing.** The OpenTelemetry spans from [`../sre-observability/26-llm-and-ai-observability.md`](../sre-observability/26-llm-and-ai-observability.md)
  already hold most fields. The legal log is a filtered, retained projection of them.

The harmonised standard for record-keeping was not yet published at the end of 2026, so there is no official field
list yet.

---

## 7. Documentation generated from the pipeline

> **In plain words.** Technical documentation that someone writes once goes stale. Documentation built from your
> pipeline's own records stays true.

Annex IV lists what high-risk technical documentation must cover. Most of it is already in your systems:

| Annex IV item | Generate from |
|---|---|
| General description, versions | The register (§2), release tags |
| Design choices, architecture, data provenance, labelling and cleaning | ADRs, dataset manifests, data pipeline configs |
| Performance, including accuracy for different groups | Eval runs with dataset hashes and per-slice metrics ([`08`](08-evaluation-methodology.md)) |
| Risk management | The risk register, linked to evals and mitigations |
| Changes over the lifecycle | Git history and the change log |
| Standards applied | Your compliance mapping |
| Post-market monitoring plan | Your monitoring dashboards and alert definitions |

Keep the generated document versioned with the system, and keep it ten years after release. Model cards and system
cards are the usual carriers. For GPAI models, the Commission's code of practice includes a model documentation
form.

---

## 8. Human oversight you can actually use

> **In plain words.** "A human approves it" is only oversight if the human can understand the output, notice when it
> is wrong, overrule it, and stop the system.
>
> **Real-world example.** Recruiters see a single score per applicant and approve the top ten every morning. They
> never see why, never override, and nobody can switch the ranker off without a deploy. That is not oversight.

Article 14 asks that the people overseeing a high-risk system can understand its limits, stay aware of over-relying
on it (automation bias), interpret its output, decide not to use it, and interrupt it through a stop button.

| Build | Why |
|---|---|
| The reasons or evidence next to each output | People can't check what they can't see |
| An override that is as easy as accepting | Otherwise nobody overrides |
| A kill switch per feature, as a config flag | Stopping must not need a deploy |
| Override and acceptance rates on a dashboard | An acceptance rate near 100% suggests rubber-stamping |
| Two-person verification for remote biometric identification | Required by Art. 14(5) |

The same logic applies to agent approvals: a confirmation people approve without reading is not a control
([`37`](37-coding-agents-and-harness-engineering.md) §5, [`33`](33-agent-user-interfaces-and-generative-ui.md)).

---

## 9. Incidents have deadlines

> **In plain words.** Some AI incidents must be reported to authorities within days. Put the deadlines in the runbook
> before you need them.

| Regime | What | Deadline |
|---|---|---|
| EU AI Act Art. 73 (high-risk providers) | Serious incident | Within 15 days of becoming aware |
| | Widespread infringement or serious disruption of critical infrastructure | Within 2 days |
| | Death of a person | Within 10 days |
| EU AI Act Art. 55 (GPAI with systemic risk) | Serious incident | Without undue delay, to the AI Office |
| California SB 53 (frontier developers) | Critical safety incident | 15 days, or 24 hours if there is imminent danger of death or serious injury (per law-firm summaries) |

A serious incident under the AI Act includes death or serious harm to health, serious and irreversible disruption of
critical infrastructure, breach of fundamental-rights law, and serious harm to property or the environment.

**In practice:** add an "AI serious incident" severity to on-call, name who decides whether an incident is
reportable, and keep the fields regulators ask for ready: system id, date, description, impacts and stakeholders
(the minimum set NIST's generative AI profile suggests).

---

## 10. If you train or heavily modify models

> **In plain words.** GPAI model providers have their own duties: documentation, information for downstream builders,
> a copyright policy, and a public summary of training data.

| Duty (Art. 53) | Engineering task |
|---|---|
| Technical documentation of the model | Training and eval records, generated (§7) |
| Information for downstream providers | Capabilities, limits, intended uses, in your model card and API docs |
| A copyright policy, respecting rights reservations | A crawler that follows robots.txt (RFC 9309) and other machine-readable opt-outs, publishes its user agent and doesn't bypass paywalls |
| A public summary of training content | The AI Office's template |

Open-source models are exempt from the first two, not from the copyright policy or the training summary. Models
presumed to have systemic risk (trained with more than 10^25 FLOPs) add adversarial testing, risk mitigation,
incident reporting and cybersecurity (Art. 55).

The voluntary **GPAI Code of Practice** (July 2025) is how most large providers show compliance. Its signatory list,
read on 2026-12-30, includes Amazon, Anthropic, Google, IBM, Microsoft, Mistral and OpenAI. xAI signed only the
safety chapter. Meta is not on the list. Agent-readable site policies and the crawler side are in
[`35` §7](35-browser-and-computer-use-agents.md#7-making-your-own-site-work-for-agents).

---

## 11. Frameworks: NIST, ISO and the first EU standard

> **In plain words.** Frameworks don't create legal duties by themselves. They give you a structure that auditors and
> customers recognise.

| Framework | What it is | State at the end of 2026 |
|---|---|---|
| NIST AI RMF 1.0 | Four functions: Govern, Map, Measure, Manage | The current final version |
| NIST AI 600-1, Generative AI Profile (July 2024) | 12 generative-AI risks, from confabulation to information security, with suggested actions | Current |
| NIST SP 2400-101 (draft) | A backward-compatible successor to RMF 1.0, with more on agentic and generative systems. Titled "SI RMF 2.0" because a September 2026 executive order told federal agencies to say "Super Intelligence" instead of "AI" | Draft of 9 Dec 2026; comments until 8 Feb 2027 |
| ISO/IEC 42001:2023 | An AI management system standard; certifiable | Current |
| ISO/IEC 42005:2025, 42006:2025 | AI impact assessment; requirements for bodies that certify 42001 | Published 2025 |
| EN 18286 | The first harmonised standard under the AI Act: quality management systems | Referenced in October 2026. The other areas (logging, robustness, oversight and more) are pending |

ISO/IEC 42001 certification alone does not give a presumption of conformity with the AI Act. EN 18286 does, for the
quality-management duty, and law-firm commentary describes it as designed to sit on top of 42001.

Texas TRAIGA gives a safe harbour for problems found through reviews or red-teaming aligned with the NIST AI RMF. That
is a concrete reason to keep red-team results ([`17`](17-safety-guardrails-and-prompt-injection.md)).

---

## 12. The United States and elsewhere

> **In plain words.** The US has no federal AI statute. States have passed their own laws, and the federal
> government is trying to limit them.

**Federal.** No federal AI law and no law that preempts state AI laws, as of December 2026. A December 2025 executive
order set up a Justice Department task force to challenge state AI laws, and a March 2026 White House framework asked
Congress to preempt them. Executive orders do not themselves override state law.

| State | Law | State at the end of 2026 |
|---|---|---|
| Colorado | SB 24-205 was delayed, then repealed and replaced by SB 26-189 (automated decision-making technology), signed 14 May 2026 | Duties from 1 Jan 2027: documentation from developers to deployers, notice at the point of use, explanation of adverse decisions within 30 days, human review on request, three-year records. Attorney General enforcement only |
| California | SB 53, the frontier AI transparency law | Frontier developers publish safety frameworks and transparency reports and report critical incidents |
| California | AI Transparency Act (SB 942, amended by AB 853 and SB 1000) | Latent provenance for generated images, video and audio, and a verification tool. Operative since 2 Aug 2026 |
| Texas | TRAIGA | In effect since 1 Jan 2026: bans certain intentional harms, requires disclosure in government and health-care settings |

**Elsewhere.** China's labelling measures (since September 2025) require visible and metadata labels on generated
content and keep logs at least six months in some cases. South Korea's AI Basic Act (since January 2026) requires
advance notice and labels, with extra duties for high-impact systems and a grace period on fines. The UK has no AI
bill and regulates through existing sector regulators.

The US state summaries rest partly on law-firm and policy-site summaries, marked in the sources.

---

## 13. Fines

EU AI Act maximums (Art. 99 and Art. 101), whichever is higher, except for small companies, where the lower applies:

| Breach | Up to |
|---|---|
| Prohibited practices | €35 million or 7% of worldwide annual turnover |
| Most other obligations, **including Art. 50 transparency** | €15 million or 3% |
| Misleading information to authorities | €7.5 million or 1% |
| GPAI providers (fined by the Commission) | €15 million or 3% |

---

## 14. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Classifying by model ("we use GPT, so OpenAI is responsible") | You miss that you are the provider (Art. 25) | Classify per use case (§1, §2) |
| Planning for high-risk duties in August 2026 | Wasted urgency, and the live duties ignored | The amended timeline (§3) |
| "Tell the user you're an AI" in the system prompt only | The model can omit it | The notice in code and UI (§4) |
| Marking in metadata only | Stripped by the first re-encode | Credentials plus watermark, preserved in your own pipeline (§5) |
| Full personal data copied into every log line | Retention fights with GDPR | References plus retention classes (§6) |
| A Word document written once for the auditor | Out of date at the next release | Documentation generated from the pipeline (§7) |
| "Human in the loop" who approves everything | No real oversight | Evidence, easy override, kill switch, override metrics (§8) |
| No AI incident class in on-call | Missed reporting deadlines | Runbook with the clocks (§9) |
| Treating ISO 42001 as AI Act compliance | No presumption of conformity | 42001 as structure, EN 18286 and the Act's own duties (§11) |

---

## 15. Interview questions

**1. You build a hiring tool on a third-party model API. What does the AI Act require of you?** You are the provider of
a high-risk system (employment, Annex III), from 2 December 2027 under the amended timeline. Risk management, data
governance, automatic logs kept at least six months, technical documentation, human oversight, accuracy and
robustness, registration and conformity assessment, plus incident reporting. Start with the register and the logs.

**2. What applies to a customer chatbot in the EU today?** Article 50(1): people must be told they are interacting with
AI, unless it is obvious. It has applied since 2 August 2026. Build the notice in the UI and log it.

**3. Design logging for a high-risk AI feature that also must honour GDPR erasure.** Structured events with references
to inputs held elsewhere, retention classes enforced by storage, tamper evidence, and deletion that removes the
referenced object while keeping a minimal event.

**4. Your marketing image generator serves EU users. What do you build?** Machine-readable marking on every output (C2PA
credentials and an invisible watermark), a pipeline that doesn't strip them, and visible labels where content is a
deepfake. For systems already on the market before August 2026, marking was due by 2 December 2026.

**5. Does ISO/IEC 42001 certification make you AI Act compliant?** No. It is a management-system structure. The first
harmonised standard, EN 18286 for quality management, gives presumption of conformity for that duty only.

---

## Sources

Read on 2026-12-30:

- AI Act, consolidated as of 27 July 2026, on the Commission's AI Act Service Desk (articles 3, 5, 11–14, 18, 19,
  25, 26, 50, 51, 53, 55, 72, 73, 99, 101, 111, 113 and annexes III and IV):
  https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-113 (and the matching article pages)
- Digital Omnibus on AI, Regulation (EU) 2026/1744: https://eur-lex.europa.eu/eli/reg/2026/1744/oj/eng
- Commission: AI regulatory framework and timeline https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai ;
  quick facts on transparency rules https://digital-strategy.ec.europa.eu/en/factpages/quick-facts-transparency-rules-ai-systems ;
  code of practice on marking and labelling (June 2026)
  https://digital-strategy.ec.europa.eu/en/news/commission-publishes-code-practice-marking-and-labelling-ai-generated-content ;
  Art. 50 guidelines (July 2026)
  https://digital-strategy.ec.europa.eu/en/news/commission-publishes-guidelines-transparency-obligations-providers-and-deployers-certain-ai-systems ;
  GPAI code of practice and signatories https://digital-strategy.ec.europa.eu/en/policies/gpai-code-practice ; GPAI
  guidelines https://digital-strategy.ec.europa.eu/en/policies/guidelines-gpai-providers ; draft high-risk
  classification guidelines https://digital-strategy.ec.europa.eu/en/library/draft-commission-guidelines-classification-high-risk-ai-systems ;
  standardisation https://digital-strategy.ec.europa.eu/en/policies/ai-act-standardisation
- NIST: AI RMF https://www.nist.gov/itl/ai-risk-management-framework ; AI 600-1
  https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.600-1.pdf ; draft successor (2026-12-09)
  https://www.nist.gov/news-events/news/2026/12/nist-drafts-updated-super-intelligence-risk-management-framework-seeks
- ISO: https://www.iso.org/standard/42001 ; https://www.iso.org/standard/42005 ; https://www.iso.org/standard/42006
- US federal: EO 14365 https://www.govinfo.gov/content/pkg/FR-2025-12-16/html/2025-23092.htm ; White House legislative
  recommendations (2026-03-20)
  https://www.whitehouse.gov/wp-content/uploads/2026/03/03.20.26-National-Policy-Framework-for-Artificial-Intelligence-Legislative-Recommendations.pdf ;
  EO 14434 https://www.whitehouse.gov/presidential-actions/2026/09/inaugurating-the-era-of-super-intelligence/
- Colorado: SB 25B-004 https://leg.colorado.gov/bills/sb25b-004 ; SB 26-189 https://leg.colorado.gov/bills/SB26-189
- Texas Attorney General on TRAIGA: https://www.texasattorneygeneral.gov/consumer-protection/file-consumer-complaint/consumer-ai-rights
- Secondary summaries: California SB 53 (Future of Privacy Forum)
  https://fpf.org/blog/californias-sb-53-the-first-frontier-ai-law-explained/ ; California AI Transparency Act and SB 1000
  (Morgan Lewis, Eversheds Sutherland, Latham & Watkins)
  https://www.morganlewis.com/pubs/2026/08/new-california-ai-disclosure-rules-become-operative ,
  https://www.lw.com/en/insights/2026/10/newest-slate-of-ai-laws-keeps-california-at-the-forefront-of-us-regulation ;
  EN 18286 (Orrick) https://www.orrick.com/en/Insights/2026/10/First-Harmonised-Technical-Standard-Published-Under-the-EU-AI-Act ;
  China's labelling measures (China Law Translate) https://www.chinalawtranslate.com/en/AI-labeling/ ; South Korea
  (Cooley) https://www.cooley.com/news/insight/2026/2026-01-27-south-koreas-ai-basic-act-overview-and-key-takeaways ; UK
  (IAPP) https://iapp.org/news/a/king-s-speech-signals-diffuse-uk-digital-policy-agenda-but-no-ai-bill

The EU dates come from the Commission's consolidated pages; the end of the Omnibus text on EUR-Lex could not be read
in full here. The California, Korean and UK points rest on the secondary summaries listed. Laws in this area change
often; check the dates before you rely on them.
