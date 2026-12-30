# 43 — Synthetic data for evaluation and training

> **Prerequisites:** [`08-evaluation-methodology.md`](08-evaluation-methodology.md) §3 (golden sets, and §3.5 on synthetic
> queries), [`01-embeddings-and-representation.md`](01-embeddings-and-representation.md) §10.4 (synthetic queries for
> retriever fine-tuning). Useful: [`appendix-o-training-agents-rlvr-and-the-alternatives.md`](appendix-o-training-agents-rlvr-and-the-alternatives.md)
> (whether to train at all), [`41-small-and-on-device-models.md`](41-small-and-on-device-models.md) §10 (distillation
> terms), [`25-memory-and-state-management.md`](25-memory-and-state-management.md) (personal data).
>
> **THESIS:** Synthetic data is cheap coverage, not ground truth. Generate from real seeds, vary on purpose, filter
> harder than you generate, and keep it out of your test set. For evaluation, trust it for *comparing* systems, check
> it against a few hundred human labels, and never report an absolute score from it alone. For training, keep real
> data in the mix, record which model made every example, and read that model's terms first.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Where synthetic data is used now](#1-where-synthetic-data-is-used-now)
2. [Generation methods](#2-generation-methods)
3. [Filtering is the real work](#3-filtering-is-the-real-work)
4. [Synthetic evaluation sets](#4-synthetic-evaluation-sets)
5. [Validating a synthetic set against humans](#5-validating-a-synthetic-set-against-humans)
6. [Contamination, in both directions](#6-contamination-in-both-directions)
7. [Model collapse: what the evidence says](#7-model-collapse-what-the-evidence-says)
8. [Privacy: synthetic is not anonymous](#8-privacy-synthetic-is-not-anonymous)
9. [Terms and licences](#9-terms-and-licences)
10. [A pipeline you can run](#10-a-pipeline-you-can-run)
11. [Anti-patterns](#11-anti-patterns)
12. [Interview questions](#12-interview-questions)
13. [Sources](#sources)

---

## Start here — the whole chapter in plain words

**The problem.** A team has a RAG product and no labelled data. They ask a model to write 2,000 questions from their
documents, with answers. Their system scores 91% on the set. Real users report far more failures. The generated
questions reused the documents' own words, so retrieval found them easily. Real users don't write that way.

**What to do.**

1. Start from real things: real documents, real user questions, real tickets (§2).
2. Vary on purpose: different kinds of question, difficulty, personas, and some questions with no answer (§2, §4).
3. Filter hard: remove duplicates, wrong answers, questions that leak the answer, and near-copies of your test set (§3, §6).
4. Check the synthetic set against a few hundred human labels before you rely on it (§5).
5. Use it to compare system versions. Don't quote its absolute scores as real quality (§4).
6. For training, keep real data in every round, and use only generators whose terms allow it (§7, §9).

### Terms used in this chapter

| Term | Meaning |
|---|---|
| **Synthetic data** | Examples written by a model rather than collected from people or the world |
| **Seed** | The real material a generator starts from: a document, a question, a task |
| **Contamination** | Test items, or close copies, ending up in training data |
| **Decontamination** | Removing those items before training |
| **Model collapse** | Quality and diversity falling when models are trained repeatedly on their own outputs |
| **Prediction-powered inference (PPI)** | Correcting scores from an automatic judge with a small set of human labels |
| **Self-preference** | A judge model rating outputs from its own model family higher |

---

## 1. Where synthetic data is used now

> **In plain words.** Most modern models were post-trained largely on synthetic data, and most teams' first eval set is
> synthetic. Both work, with care.

| Use | Example | Source |
|---|---|---|
| Alignment data | Over 98% of Nemotron-4 340B's alignment data was synthetic, filtered by a reward model | NVIDIA, 2024 |
| Training throughout | Phi-4 (14B) used synthetic data throughout training and surpassed its GPT-4 teacher on STEM question answering | Microsoft, 2024 |
| AI feedback instead of human labels | Constitutional AI replaced human harmlessness labels with AI feedback, guided by written principles | Anthropic, 2022 |
| Retriever training | Promptagator built task-specific retrievers from no more than 8 examples per task | Google, 2022 |
| Evaluation | RAGAS and ARES generate test questions from your corpus ([`08` §3.5](08-evaluation-methodology.md#35-synthetic-queries-useful-and-distributionally-wrong)) | — |
| Agent environments and tasks | Generated tasks and checkers for agent training ([appendix O](appendix-o-training-agents-rlvr-and-the-alternatives.md)) | — |

---

## 2. Generation methods

> **In plain words.** The recipes differ in where the variety comes from: the model's own ideas, rewrites, personas, or
> your documents.

| Method | Idea | Reported |
|---|---|---|
| Self-Instruct (2022) | The model writes new instructions from a small seed set, then answers them | 33% absolute gain over plain GPT-3 on a large instruction benchmark |
| Alpaca (2023) | 52,000 demonstrations from a commercial model, used to fine-tune LLaMA 7B | Cost under $500. Released for research only, because of the API's terms (§9) |
| Evol-Instruct / WizardLM (2023) | Rewrite seed instructions into harder and broader versions, step by step | Raters preferred the evolved instructions to human-written ones |
| Magpie (2024) | Give an aligned chat model only the start of its chat template; it writes a plausible user question itself | 4M pairs generated, 300K kept |
| Persona Hub (2024) | One billion personas drawn from web data, used to vary the point of view of each prompt | Diversity without hand-written variation |
| "Textbooks" (Phi-1, 2023) | Generated textbook-style explanations and exercises, plus filtered web data | A 1.3B model with 50.6% pass@1 on HumanEval |
| Cosmopedia (2024) | 25 billion tokens of generated text seeded from educational sources and web clusters | Published with its decontamination step (§6) |
| Query generation for retrieval (doc2query, InPars, Promptagator) | Write the questions a document answers | Retrievers trained only on such pairs beat BM25 (InPars) |

**Three rules hold across all of them.**

1. **Seed from real material.** Your documents, logs and tickets anchor the distribution. Purely invented seeds drift.
2. **Vary deliberately.** Diversity doesn't appear by itself: models repeat their favourite phrasings. Vary task type,
   difficulty, persona, length and format, and measure diversity (§10).
3. **Generate more than you keep.** Magpie kept 300K of 4M. Filtering is where quality comes from (§3).

---

## 3. Filtering is the real work

> **In plain words.** A small, clean set beats a big noisy one. Budget more effort for filtering than for generating.
>
> **Real-world example.** AlpaGasus filtered the 52,000 Alpaca examples down to 9,000 with a model judge. The smaller
> set trained a better model, 5.7× faster.

| Filter | Removes | How |
|---|---|---|
| Exact and near-duplicate removal | Repeats, which models then memorise | Hashing; embedding similarity with a checked threshold. Lee et al. (2022) found one 61-word sentence repeated over 60,000 times in C4, and deduplicated models emitted memorised text about 10× less |
| Judge or reward model | Wrong, unhelpful or rambling answers | Score named attributes (Nemotron's reward model scored helpfulness, correctness, coherence, complexity and verbosity) and keep the top share |
| Mechanical checks | Invented quotes, broken code, wrong format | Exact-match quotes against the source; run the code; validate the schema ([`08` §3.5](08-evaluation-methodology.md#35-synthetic-queries-useful-and-distributionally-wrong)) |
| Answer leakage | Questions that contain the answer's words or concepts | §4 |
| Decontamination | Copies of eval items | §6 |
| Diversity check | Clusters of near-identical items | Cluster embeddings; cap items per cluster |

**Watch the judge's own bias.** Panickssery et al. (2024) found that models recognise their own outputs above chance,
and that the better they recognise them, the more they prefer them. If one model family generates, judges and
powers the system being tested, scores inflate. Use a different family for at least one of the three, or calibrate
against humans (§5).

---

## 4. Synthetic evaluation sets

> **In plain words.** A synthetic eval set is good at telling you whether version B is better than version A. It is bad
> at telling you how good either one really is.

[`08` §3.5](08-evaluation-methodology.md#35-synthetic-queries-useful-and-distributionally-wrong) has the core rules: span
labels as exact substrings, no compound questions, embedding dedupe, and "never report an absolute quality number
off a purely synthetic set". Newer evidence sharpens them.

| Finding | Source | What it means |
|---|---|---|
| LLM-generated queries and judgments can build test collections that rank retrieval systems reliably | Rahmani et al., 2024 | Fine for comparing systems |
| Their bias can be significant for absolute scores, and smaller for comparing systems | Rahmani et al., 2025 | Report deltas, not levels |
| Simulated queries often presuppose knowledge only the answer document has: 7.4% of non-generic concepts, in 97 of 100 topics studied. Standard checks (overlap, diversity, effectiveness) didn't catch it; no prompt removed it; filtering concepts by where they came from removed 99% | Ma et al., 2026 | Generated questions are easier than real ones in a way you can't see without looking |
| Synthetic-trained judges, corrected with a few hundred human labels, gave reliable RAG scores | ARES, 2023 | The human sample is what makes it trustworthy (§5) |

**Make the set harder and more realistic.**

| Technique | Why |
|---|---|
| Generate from a summary or topic of the document, not the exact chunk | Fewer of the chunk's words leak into the question |
| Paraphrase questions after generation | Removes source phrasing |
| Filter questions whose key terms appear only in the answer document | The leakage Ma et al. measured |
| Add multi-hop questions that need two or more documents | Single-hop is what generators default to |
| Add unanswerable questions | Tests abstention ([`08` §10.5](08-evaluation-methodology.md#105-abstention-the-metric-almost-nobody-has)) |
| Mix in real questions from logs as soon as you have traffic | Real questions are the calibration |

---

## 5. Validating a synthetic set against humans

> **In plain words.** Before trusting a synthetic set, check that it agrees with people on a sample.

1. **Draw a stratified sample** of a few hundred items across question types and difficulty.
2. **Have people label them**, with at least two labellers on part of the sample to measure their own agreement
   ([`08` §3.7](08-evaluation-methodology.md#37-human-labels-agreement-before-volume)).
3. **Check item quality:** share of questions people judge answerable, unambiguous and realistic; share of reference
   answers they judge correct.
4. **Check rankings:** run three or four system versions on both the synthetic set and the human sample. The order
   should match. If it doesn't, the synthetic set can't be used to choose between them.
5. **Correct the scores** with prediction-powered inference if you report intervals from an automatic judge.
6. **Repeat** when the corpus, the generator or the judge changes.

Shankar et al. (EvalGen, 2024) found that people refine their grading criteria while they grade ("criteria drift").
Expect the rubric to change during the first labelling round, and re-grade the first batch afterwards.

---

## 6. Contamination, in both directions

> **In plain words.** Keep your test items out of your training data, and remember that data generated by a frontier
> model may already contain public benchmark items.

| Method | Catches | Misses |
|---|---|---|
| n-gram overlap (GPT-3 used 13-grams; Cosmopedia 10-grams plus a similarity ratio) | Verbatim copies | Paraphrases and translations: Yang et al. (2023) trained a 13B model on rephrased test items and reached GPT-4-level benchmark scores |
| Embedding or model-based paraphrase detection | Rewordings | Costs more; needs a threshold you checked |
| Min-K% probability (2023) | Text a model has probably seen, from its rare-token probabilities | Needs model access; a statistical signal, not proof |
| Guided completion (2023) | Models that complete a benchmark item from its first part | Prompt-sensitive |
| Exchangeability test (Oren et al., 2023) | Models that prefer the benchmark's original order, with provable guarantees | Needs log-probabilities |
| A fresh holdout (the GSM1k pattern, 2024) | Overfitting to a public benchmark: some model families dropped up to 8% on a freshly written look-alike | Must be kept private |

GPT-3's own paper admitted that a bug meant detected overlaps were only partly removed. Yang et al. also found
benchmark overlap in synthetic data generated by GPT-3.5 and GPT-4. So run decontamination on synthetic data too,
and keep a private, freshly written test set that never leaves your control.

---

## 7. Model collapse: what the evidence says

> **In plain words.** Training repeatedly on your own outputs, *instead of* real data, loses the rare cases first. Keep
> real data in the mix and it mostly doesn't happen. "Mostly" is doing work in that sentence.

| Result | Setting | Finding |
|---|---|---|
| Shumailov et al., *Nature*, July 2024 | Language models (OPT-125m) and others, each generation trained on the previous one's output | Indiscriminate use of generated content causes irreversible defects; the tails of the distribution disappear. Keeping 10% of the original data each generation left only minor degradation |
| Alemohammad et al., 2023 ("self-consuming models go MAD") | Image generators | Without enough fresh real data per generation, quality or diversity declines |
| Gerstgrasser et al., 2024 | Language models, diffusion models, VAEs | *Accumulating* synthetic data alongside the original real data avoids collapse; test error stays bounded |
| Dohmatob et al., 2024 ("strong model collapse") | A theoretical regression setting | Even a small synthetic share (1% in their example) can still hurt, and larger models can amplify it in some regimes |

These use different settings and don't contradict each other. None is a study of frontier pretraining. The
practical rules: accumulate rather than replace, keep real data in every round, track diversity and rare-case
accuracy across rounds, and be most careful when real data is scarce.

---

## 8. Privacy: synthetic is not anonymous

> **In plain words.** Data generated from personal data can still reveal that personal data. Only a formal method like
> differential privacy gives a guarantee.

- **Stadler, Oprisanu and Troncoso (2022)** found synthetic data either failed to prevent inference attacks or lost its
  usefulness, and that the privacy gain was hard to predict.
- **Differentially private generation** works: Yue et al. (2023) fine-tuned a generator with differential privacy and
  sampled synthetic text competitive with non-private versions on their tasks.
- **Generators memorise.** A model fine-tuned on support tickets can reproduce a customer's address in a "synthetic"
  ticket. Scan outputs for personal data like any other text ([`17`](17-safety-guardrails-and-prompt-injection.md)).

Treat synthetic data made from personal data as personal data until a privacy review says otherwise. That is a
cautious engineering rule; your data-protection officer decides the legal position.

---

## 9. Terms and licences

> **In plain words.** You own what an API generates for you, but most providers forbid using it to build a model that
> competes with them.

Read on 2026-12-30:

| Source | Says |
|---|---|
| OpenAI Terms of Use | You may not use output to develop models that compete with OpenAI. OpenAI assigns you its rights in the output |
| OpenAI Services Agreement (business and API) | The same restriction, with an exception for models that sort or organise data (such as embedding or classifier models) if they aren't distributed or sold, and for fine-tuning OpenAI's own models |
| Anthropic Commercial Terms | Customers may not use the services to build a competing product or service, including to train competing AI models, except as Anthropic expressly approves |
| Gemini API terms | You may not use the services to develop models that compete with them; search-grounding results may not be used for training |
| Llama 2 licence | Outputs may not be used to improve any other large language model |
| Llama 3.1 licence | Outputs may be used to train other models; a distributed result must start its name with "Llama" |
| NVIDIA Open Model License (Nemotron-4) | Allows use of the models and their outputs |

**Record lineage for every dataset:** generator model and version, provider, licence, date, prompt template, seed
source, and filters applied. When a licence question comes up a year later, that record is the only answer. Alpaca's
authors released it for research only because of exactly this kind of term.

---

## 10. A pipeline you can run

```
real seeds (documents, logs, tickets)
  → generate N× more than needed, varied by type, difficulty, persona
  → mechanical checks (exact quotes, code runs, schema)
  → judge or reward filter, from a different model family
  → dedupe (exact + near-duplicate), cap per cluster
  → leakage filter (answer-side terms), decontaminate against every eval set
  → human validation sample (§5)
  → versioned dataset with lineage (§9)
```

Record these numbers for each version:

| Measure | Why |
|---|---|
| Kept ÷ generated, per filter | Shows which filter does the work |
| Diversity: distinct n-grams, embedding cluster count | Catches repetition |
| Human agreement on the validation sample | Whether to trust the set at all |
| Ranking agreement with the human sample | Whether to use it for decisions |
| Overlap with eval sets after decontamination | Should be zero by your best method |

---

## 11. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Generating questions from the exact chunk, unfiltered | Easy questions, inflated scores | Summaries, paraphrase, leakage filter (§4) |
| Quoting the absolute score of a synthetic eval | Overstated quality | Deltas only, validated against humans (§4, §5) |
| Same model family generates, judges and answers | Self-preference inflates scores | Mix families or calibrate (§3) |
| n-gram decontamination only | Paraphrased test items leak in | Add paraphrase detection and a private holdout (§6) |
| Replacing real data with synthetic each round | Rare cases disappear | Accumulate; keep real data (§7) |
| Calling synthetic data anonymous | Privacy incidents | Differential privacy or treat as personal (§8) |
| No record of which model made the data | Unanswerable licence questions | Lineage per dataset (§9) |

---

## 12. Interview questions

**1. You have a corpus and no users. How do you build an eval set?** Generate from summaries and topics of real
documents, with varied types, multi-hop and unanswerable questions; mechanical checks; a judge from another model
family; dedupe; leakage filter. Then a few hundred human labels to check item quality and ranking agreement. Report
deltas between versions, not absolute scores, until real traffic arrives.

**2. Your synthetic eval says 91%, users say it's bad. Why?** Generated questions borrow the documents' words and
concepts, are single-hop and well-formed, and may share a model family with the system and the judge. The set
measures how well the system answers questions shaped like its own sources.

**3. Does training on synthetic data cause model collapse?** When it replaces real data over many rounds, yes, and the
rare cases go first. When synthetic data is accumulated alongside real data, studies found error stays bounded.
Some theoretical settings show even a small synthetic share can hurt, so keep real data and watch rare-case
accuracy.

**4. How do you keep benchmarks out of training data?** n-gram overlap plus paraphrase detection, applied to synthetic
data too; probes on the trained model; and a private, freshly written holdout.

**5. Can we fine-tune our model on a commercial API's outputs?** Check the terms: OpenAI, Anthropic and Google forbid
using outputs to build competing models, with narrow exceptions such as OpenAI's for internal embedding and
classifier models. Record lineage, and get legal review.

---

## Sources

Read on 2026-12-30:

- Generation: Self-Instruct https://arxiv.org/abs/2212.10560 ; Alpaca https://crfm.stanford.edu/2023/03/13/alpaca.html ;
  Evol-Instruct https://arxiv.org/abs/2304.12244 ; Magpie https://arxiv.org/abs/2406.08464 ; Persona Hub
  https://arxiv.org/abs/2406.20094 ; Phi-1 https://arxiv.org/abs/2306.11644 ; Phi-4 https://arxiv.org/abs/2412.08905 ;
  Cosmopedia https://huggingface.co/blog/cosmopedia ; Nemotron-4 340B https://arxiv.org/abs/2406.11704 and
  https://blogs.nvidia.com/blog/nemotron-4-synthetic-data-generation-llm-training ; Constitutional AI
  https://arxiv.org/abs/2212.08073
- Retrieval and evaluation: doc2query https://arxiv.org/abs/1904.08375 ; InPars https://arxiv.org/abs/2202.05144 ;
  Promptagator https://arxiv.org/abs/2209.11755 ; RAGAS test data generation
  https://docs.ragas.io/en/latest/concepts/test_data_generation/rag/ ; synthetic test collections
  https://arxiv.org/abs/2405.07767 ; bias in synthetic evaluation data https://arxiv.org/abs/2506.10301 ; the curse of
  knowledge in query simulation https://arxiv.org/abs/2608.25245 ; ARES https://arxiv.org/abs/2311.09476 ; EvalGen
  https://arxiv.org/abs/2404.12272
- Filtering: AlpaGasus https://arxiv.org/abs/2307.08701 ; deduplication https://arxiv.org/abs/2107.06499 ;
  self-preference https://arxiv.org/abs/2404.13076
- Contamination: GPT-3 https://arxiv.org/abs/2005.14165 ; rephrased samples https://arxiv.org/abs/2311.04850 ; Min-K%
  https://arxiv.org/abs/2310.16789 ; guided instruction https://arxiv.org/abs/2308.08493 ; exchangeability test
  https://arxiv.org/abs/2310.17623 ; GSM1k https://arxiv.org/abs/2405.00332
- Collapse: Shumailov et al., *Nature* 2024 https://pmc.ncbi.nlm.nih.gov/articles/PMC11269175/ ; Alemohammad et al.
  https://arxiv.org/abs/2307.01850 ; Gerstgrasser et al. https://arxiv.org/abs/2404.01413 ; Dohmatob et al.
  https://arxiv.org/abs/2410.04840
- Privacy: Stadler et al. https://arxiv.org/abs/2011.07018 ; Yue et al. https://arxiv.org/abs/2210.14348
- Terms: OpenAI https://openai.com/policies/terms-of-use/ and https://openai.com/policies/services-agreement/ ;
  Anthropic https://www.anthropic.com/legal/commercial-terms ; Gemini API https://ai.google.dev/gemini-api/terms ;
  Llama 2 https://github.com/meta-llama/llama/blob/main/LICENSE ; Llama 3.1 https://www.llama.com/llama3_1/license/

Most papers were read as abstracts; the *Nature* paper was read in full. The privacy rule in §8 is engineering
caution, not a legal finding.
