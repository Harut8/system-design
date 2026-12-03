# 18 — Graphite Query Language for GPU Capacity Management

> PromQL thinks in label vectors. Graphite thinks in dotted paths pushed through a pipe of functions. Plenty of GPU fleets still answer capacity questions in Graphite: the M3 stack, an older carbon/whisper cluster, or a Grafana Graphite datasource nobody has migrated yet. This chapter teaches the language through the questions a capacity review actually asks. It uses one fleet (10 services × 8 GPUs) and 10 tasks with verified solutions.

Chapter 12 covers capacity planning in general and chapter 17 covers the SQL path. [`sre-observability/10-query-layer.md` §2.11](../sre-observability/10-query-layer.md#211-m3ql--the-graphite-native-cousin-of-promql) goes deep on M3QL semantics: the source-level maths of percentiles, counters and `xFilesFactor`. This chapter is the applied version: given a business question about GPUs, which Graphite expression answers it, and why does the obvious one answer a different question.

Every query and every number here comes from running the lab in [`labs/graphite-capacity/`](labs/graphite-capacity/README.md) against graphite-web 1.1.10. You can reproduce all of them.

---

## Contents

1. [The fleet and the questions](#1-the-fleet-and-the-questions)
2. [Naming GPU metrics in Graphite](#2-naming-gpu-metrics-in-graphite)
3. [The language in fifteen minutes](#3-the-language-in-fifteen-minutes)
4. [From requirement to query](#4-from-requirement-to-query): the method, and the confusing pairs
5. [Lab setup](#5-lab-setup)
6. [Ten capacity tasks with solutions](#6-ten-capacity-tasks-with-solutions)
7. [The capacity review one-pager](#7-the-capacity-review-one-pager)
8. [Running this in production](#8-running-this-in-production)
9. [Review questions](#9-review-questions)

---

## 1. The fleet and the questions

One platform team runs 10 services. Each service owns one HGX node with 8 × H100 80 GB, so the fleet has **80 GPUs**. At an assumed blended **$2.50 per GPU-hour** that costs about **$146k a month**. Change the rate to yours; every dollar figure below scales linearly.

| Service | Host | Workload | What it looks like from the outside |
|---|---|---|---|
| `chat-llm` | gpu-node-01 | LLM chat inference (vLLM) | Busy in the daytime, growing |
| `embed` | gpu-node-02 | Embedding API + nightly re-index | Quiet most of the day |
| `rerank` | gpu-node-03 | Cross-encoder reranker | Quiet |
| `asr` | gpu-node-04 | Speech-to-text | Moderate, with p99 complaints |
| `ocr` | gpu-node-05 | Document OCR | Quiet |
| `recsys-rank` | gpu-node-06 | Recommendation ranking | Busy, steady |
| `finetune` | gpu-node-07 | Continuous fine-tuning (DDP) | Busy |
| `batch-eval` | gpu-node-08 | Model evaluation jobs | Busy in business hours |
| `image-gen` | gpu-node-09 | Diffusion image generation | "95 % utilized" |
| `research-nb` | gpu-node-10 | Research notebooks | ¯\\\_(ツ)\_/¯ |

The questions arrive in plain English. They come from a VP, from finance, from a service owner who wants more GPUs, and from the on-call engineer:

- "Are all 80 GPUs even working?"
- "What is our real utilization?" (The slide says 46 %. Is it?)
- "Who is sitting on GPUs and not using them, and what does that cost?"
- "chat-llm wants 8 more GPUs. Do they need them, and by when?"
- "asr says it is GPU-bound. Is it?"
- "Can we stop buying GPUs for a quarter?"

Each one becomes a Graphite expression. Most of the skill lies in turning the question into the right expression. Typing the functions is the easy part.

---

## 2. Naming GPU metrics in Graphite

In Graphite **the name is the schema**. Every grouping you will ever do is "collapse or keep node *N* of the dotted path", so the order of path segments is a decision you live with for years.

```
gpu.prod.<service>.<host>.<gpu>.<metric>
 0    1      2        3     4      5          ← node positions used by groupByNode / aliasByNode

gpu.prod.asr.gpu-node-04.gpu3.sm_active
svc.chat-llm.latency_p99_ms                   ← service-level (application) metrics
```

| Metric (node 5) | DCGM source | Unit | Notes |
|---|---|---|---|
| `util` | `DCGM_FI_DEV_GPU_UTIL` | % | "Some kernel was resident." The metric that lies (ch 00) |
| `sm_active` | `DCGM_FI_PROF_SM_ACTIVE` × 100 | % | Fraction of SMs with a warp resident. The honest-ish one |
| `fb_used_mib`, `fb_total_mib` | `DCGM_FI_DEV_FB_USED`, `FB_USED + FB_FREE` | MiB | Ship the total too, so ratios need no constants |
| `power_w`, `temp_c` | `POWER_USAGE`, `GPU_TEMP` | W, °C | |
| `sm_clock_mhz` | `DCGM_FI_DEV_SM_CLOCK` | MHz | H100 SXM boost is 1980 |
| `clock_throttled` | `CLOCK_THROTTLE_REASONS` decoded to 0/1 | bool | 1 if a HW slowdown, thermal or power-cap bit is set (appendix B) |
| `allocated` | kubelet pod-resources API | bool | 1 if a pod holds the GPU. Without this you cannot tell *waste* from *free* |

Three decisions in that layout matter more than they look:

1. **Service before host.** Capacity questions are asked per service far more often than per host, and `groupByNode(…, 2, …)` reads better than collapsing four positions. If services ever span hosts, nothing breaks: node 2 still groups correctly.
2. **Booleans as 0/1 gauges.** `clock_throttled` and `allocated` are 0/1. Averaged over time they become "fraction of time throttled" and "fraction of time held". Summed across GPUs they become "how many GPUs right now". Store booleans this way and you never need a special function.
3. **Ship denominators.** `fb_total_mib` looks redundant on a homogeneous fleet. It stops being redundant the day an H200 (141 GB) joins and every hard-coded `/ 81559` silently becomes wrong.

On a tag-enabled Graphite (1.1+) or M3, the same series can be written `sm_active;service=asr;host=gpu-node-04;gpu=3` and selected with `seriesByTag('name=sm_active','service=asr')`. Tags remove the positional fragility. Everything in this chapter translates one-for-one: `groupByNode(x, 2, f)` becomes `groupByTags(x, f, 'service')`, and `aliasByNode` becomes `aliasByTags`. The lab uses dotted names because that is what most inherited Graphite installs have.

### 2.1 Storage schema: where capacity numbers silently go wrong

Carbon decides retention and rollup **per metric name**, at file-creation time:

```ini
# storage-schemas.conf
[gpu_and_svc]
pattern    = ^(gpu|svc)\.
retentions = 1m:30d,10m:400d

# storage-aggregation.conf: first match wins
[counters]
pattern           = \.(tokens_out|requests)$
xFilesFactor      = 0
aggregationMethod = max        # a cumulative counter must keep its latest/max value, never its average

[default]
pattern           = .*
xFilesFactor      = 0          # GPU gaps are real: do not null out a 10m bucket because 6 of 10 points are missing
aggregationMethod = average    # right for %, W, °C, and 0/1 booleans (average = fraction of time)
```

> **Pitfall:** rollups flatten peaks. A 3-minute 100 % burst inside a 10-minute bucket is stored as 30 %. After 30 days the fine archive is gone, and `nPercentile(…, 95)` over last quarter is computed from 10-minute averages. It will read lower than the same p95 computed last month. Capacity reports that compare a "p95 now" with a "p95 last quarter" compare two different statistics. Pin both to the same resolution (`summarize(x, '10min', 'average')` on the recent one) or add a `max` rollup series for peak-sensitive metrics.

---

## 3. The language in fifteen minutes

A Graphite **target** is a nested function call over **series lists**. It is evaluated inside-out:

```
aliasByNode( highestAverage( groupByNode( gpu.prod.*.*.*.sm_active , 2, "average") , 3) , 0)
     ④              ③              ②                 ①
① glob: 80 series, one per GPU
② collapse to one series per service (node 2), averaging across that service's GPUs at each point
③ keep the 3 series whose average over the whole window is highest
④ rename each to node 0 of its (new) name: the service
```

It is fetched over HTTP. Time range is a request parameter, not part of the expression:

```bash
curl -G 'http://localhost:8080/render' \
  --data-urlencode 'target=groupByNode(gpu.prod.*.*.*.sm_active, 2, "average")' \
  --data-urlencode 'from=-7d' --data-urlencode 'until=now' --data-urlencode 'format=json'
```

`format=json` returns `[{"target": "asr", "datapoints": [[value, ts], …]}, …]`. Grafana adds `maxDataPoints`, which makes graphite-web **consolidate** points for display (average by default, changeable with `consolidateBy`). That is why a spike visible over 6 hours disappears over 30 days. It is a display effect, separate from the storage rollup in §2.1.

### 3.1 The function families you need for capacity work

| Family | Functions | Reduces… |
|---|---|---|
| **Select** | globs `*`, `{a,b}`, `[0-3]`; `seriesByTag`; `exclude`, `grep` | nothing; picks series |
| **Combine across series** (at each timestamp) | `sumSeries`, `averageSeries`, `maxSeries`, `minSeries`, `percentileOfSeries`, `countSeries`, `stddevSeries`, `aggregate(x, func)` | many series → one series |
| **Group across series** | `groupByNode(x, n, func)`, `groupByNodes(x, func, n…)`, `sumSeriesWithWildcards(x, n…)`, `groupByTags`, `applyByNode` | many series → one per group |
| **Transform along time** (per series, same length) | `movingAverage/Max/Min/Median/Sum`, `movingWindow(x, w, func)`, `perSecond`, `nonNegativeDerivative`, `integral`, `timeShift` | nothing; reshapes each series |
| **Bucket along time** | `summarize(x, '1d', func)`, `smartSummarize`, `hitcount` | fewer points per series |
| **Collapse a series to one number** | `nPercentile(x, n)`, `aggregateLine(x, func)`, `linearRegression`, `summarize` with a bucket ≥ the range | one value per series, drawn as a flat line |
| **Filter whole series** | `highestAverage/Max/Current`, `lowestAverage`, `averageAbove/Below`, `maximumAbove/Below`, `currentAbove/Below`, `mostDeviant`, `filterSeries`, `limit` | fewer series |
| **Filter points** | `removeAboveValue`, `removeBelowValue`, `removeAbovePercentile` | nulls out points |
| **Arithmetic** | `scale`, `offset`, `asPercent`, `divideSeries`, `divideSeriesLists`, `multiplySeries`, `multiplySeriesLists`, `diffSeries` | element-wise |
| **Nulls** | `isNonNull`, `transformNull`, `keepLastValue`, `removeEmptySeries` | turns gaps into data, or back |
| **Naming** | `alias`, `aliasByNode`, `aliasByTags`, `aliasSub` | nothing; renames |

The `func` argument in `aggregate`, `groupByNode`, `summarize` and `movingWindow` comes from one list: `average` (`avg`), `median`, `sum` (`total`), `min`, `max`, `diff`, `stddev`, `count`, `range` (`rangeOf`), `multiply`, `last` (`current`), `avg_zero`. **There is no `p95` in that list.** Percentiles exist only as `nPercentile` (along time) and `percentileOfSeries` (across series). That gap shapes several solutions below.

---

## 4. From requirement to query

Most wrong Graphite queries are syntactically valid and answer a *neighbouring* question. Graphite will never tell you that you averaged across the wrong axis. So translate the requirement explicitly **before** typing a function. Answer these five questions in order.

| # | Question | Typical answers | Decides |
|---|---|---|---|
| **Q1** | **What is the unit of the answer?** One number per *what*? | GPU · host · service · fleet | The glob, and the `groupByNode` position (4 = GPU, 3 = host, 2 = service, none = fleet) |
| **Q2** | **Which axis is reduced first: across GPUs at each moment, or along time for each GPU?** | "fleet busy *right now*" = across first · "each GPU's typical day" = time first | Function *order*. It is the single biggest source of wrong answers |
| **Q3** | **Which statistic does the decision need?** | mean → cost, chargeback · max → OOM, safety · percentile → sizing · count → inventory · fraction-of-time → waste, throttling | `average`/`max`/`sum`, `nPercentile`, `isNonNull`, a 0/1 averaged |
| **Q4** | **Over which window, at which resolution?** | last hour (incident) · 7d (weekly cycle) · 14–30d (trend) · bucket size | `from`/`until`, `summarize` bucket, `movingAverage` window, rollup awareness |
| **Q5** | **What shape is the output?** | a line to look at · one number per series · a short list of offenders | plain series · `nPercentile`/`aggregateLine`/whole-range `summarize` · `highest*`/`*Above` filters |

Worked translation: *"Which services need more GPUs next month?"*

```
Q1 unit:      service                                        → groupByNode(…, 2, …)
Q2 axis:      service load at each moment first (sum of GPUs), then look along time
Q3 statistic: sizing  → a high percentile of load, not the mean; also memory → max
Q4 window:    14d at 1m for the shape; daily peaks for the trend
Q5 shape:     one number per service (p95) + a trend line for the growing ones

→ nPercentile(groupByNode(gpu.prod.*.*.*.sm_active, 2, "average"), 95)      (task 7)
→ linearRegression(summarize(<service avg>, "1d", "max", true))              (task 9)
```

Write the five answers as a comment above the query in the dashboard JSON. The next engineer can then check intent against implementation, which is the only review that catches axis bugs.

### 4.1 The confusing pairs, side by side

Toy data for this section: 3 GPUs, 5 one-minute points.

```
          t1   t2   t3   t4   t5
gpu0:     10   20   30   40   90
gpu1:     50   50   50   50   50
gpu2:     80   85   90   95   99
```

**`nPercentile` vs `percentileOfSeries`: the percentile everyone mixes up**

| | `nPercentile(gpu*, 50)` | `percentileOfSeries(gpu*, 50)` |
|---|---|---|
| Reduces | **along time**, per series | **across series**, per timestamp |
| Output | 3 series, each a *flat line* | 1 series, varying over time |
| Toy result | gpu0: **30**, gpu1: **50**, gpu2: **90** | **50, 50, 50, 50, 90** |
| Reads as | "each GPU's median minute" | "the median GPU, at each minute" |
| Use for | sizing one service or GPU ("p95 of chat-llm load over 7 days") | fleet distribution over time ("how busy is the 90th-percentile GPU right now") |

They compose, and the order matters. `nPercentile(percentileOfSeries(gpu.prod.*.*.*.sm_active, 90), 50)` means "on a typical minute, how busy is the 90th-percentile GPU". In the lab that is **81 %**, while the fleet average is 33 %. A fleet can look idle on average and still be hot at its edge.

Both use the NIST nearest-rank method without interpolation by default (`percentileOfSeries` takes `interpolate=true`). With few points they return an actual sample: `nPercentile` of 5 points at 90 returns the maximum. Percentiles of short windows are coarse.

**`summarize` vs `movingAverage` vs `aggregateLine`: three ways to average along time**

| | Output length | Toy, gpu0 | Use for |
|---|---|---|---|
| `movingAverage(gpu0, 2)` | same as input | `·, 15, 25, 35, 65` | smoothing a noisy line at full resolution |
| `summarize(gpu0, '5min', 'average')` | one point per bucket | `38` | downsampling for long ranges; daily/weekly numbers |
| `aggregateLine(gpu0, 'average')` | flat line, value also in the name | `38` everywhere | a reference line on a panel ("7d mean") |

(`·`: for real queries graphite-web fetches one extra window *before* `from`, so the first point is filled too.)

> **Pitfall:** `summarize` defaults to **`sum`**. That suits counters of discrete events and is wrong for every gauge in this chapter. `summarize(sm_active, '1d')` on 1-minute data returns ~1440 × the average (the lab returns ~21,150 per full day for embed, which averages 14.7 %). Always pass the function: `summarize(x, '1d', 'average', true)`. The final `true` (`alignToFrom`) aligns buckets to the start of your range instead of the wall clock.

**`averageSeries` vs `averageAbove` vs `highestAverage`: aggregator or filter?**

| | Toy result | Kind |
|---|---|---|
| `averageSeries(gpu*)` | one series: `46.7, 51.7, 56.7, 61.7, 79.7` | **combine**: averages across GPUs per point |
| `averageAbove(gpu*, 45)` | `gpu1`, `gpu2` unchanged | **filter**: keeps series whose *time-average* > 45 |
| `highestAverage(gpu*, 1)` | `gpu2` unchanged | **filter**: keeps the top-N series by time-average |

The filters always rank by the **whole requested window**. `currentAbove` ranks by the last non-null point, `maximumAbove` by the window max. When a dashboard's "top 5 busiest" changes as you zoom, this is why.

**`removeBelowValue` vs `currentBelow`: hide points or drop series?**

`removeBelowValue(gpu*, 45)` keeps all three series and nulls each *point* below 45 (gpu0 becomes `-, -, -, -, 90`). `currentBelow(gpu*, 45)` drops whole *series* whose last value is below 45. Point filters build masks (§4.2). Series filters build offender lists.

**`groupByNode` vs `sumSeriesWithWildcards` vs `applyByNode`**

- `groupByNode(x, 2, "sum")` **keeps** node 2 and aggregates everything else. It names results by the kept node (`asr`). Use it by default.
- `sumSeriesWithWildcards(x, 3, 4)` **removes** nodes 3 and 4 and sums. The resulting name keeps the other nodes (`gpu.prod.asr.sm_active`). It is the same maths with inverted bookkeeping, and fragile when paths get longer.
- `applyByNode(x, 2, "<template with %>")` runs an arbitrary sub-query **per group**, with `%` replaced by the group's path prefix (`gpu.prod.asr`). It is the escape hatch for anything per-group that needs *two* metrics (a ratio, a comparison). Tasks 3, 4 and 9 use it.

**`divideSeries` vs `divideSeriesLists` vs `asPercent`**

`divideSeries(list, one_series)` divides every series by a **single** divisor. `divideSeriesLists(a, b)` divides **pairwise by position**, so both lists must have the same length and the same order. Globs that differ only in the last node sort identically, which is what makes it safe here. `asPercent(a, b)` does the same pairwise division × 100 when given two equal-length lists, or uses a single total.

**`isNonNull` vs `transformNull` vs `countSeries`**

`countSeries(x)` counts series that *exist in the window*: a GPU dead for 36 hours still counts over a 14-day range. `isNonNull(x)` is 1 where a point exists and 0 where it does not, so `sumSeries(isNonNull(x))` counts **GPUs reporting at each minute**. `transformNull(x, 0)` turns gaps into zeros. In an average that makes a dead GPU look like an idle one, which is how dashboards end up reporting broken hardware as low utilization.

**Order of reductions: "p95 of the sum" is not "the sum of p95s"**

Two services, four time slots: `day = 90, 90, 10, 10` and `night = 10, 10, 90, 90`.

```
max(sumSeries(day, night))            = max(100, 100, 100, 100) = 100   → pool needs 1 GPU's worth
sumSeries(max(day), max(night))       = 90 + 90                 = 180   → separate needs 2
```

Peaks that don't coincide don't add up. This is the maths of pooling (task 10) and the reason a fleet sized service-by-service is always oversized. Percentiles behave the same way: the p95 of the sum is at most the sum of the p95s.

### 4.2 Two idioms that cover what Graphite "can't" do

Graphite has no `WHERE metric_a > x` across two metrics and no boolean operators. Two idioms fill the gap:

```
# MASK: a 0/1 series that is 1 when a condition holds
isNonNull(removeBelowValue(svc.chat-llm.latency_p99_ms, 1500))     # 1 while p99 > 1500 ms
isNonNull(removeAboveValue(movingAverage(x, '30min'), 5))           # 1 while x ≤ 5 %

# APPLY THE MASK: keep metric B only where condition A holds
removeBelowValue(multiplySeries(<metric B>, <mask on A>), 1)        # B where A, null elsewhere
```

A mask averaged over time is "fraction of time the condition held". Summed across GPUs it is "how many GPUs meet the condition right now".

Graphite cannot do a per-bucket percentile (no `summarize(x, '1d', 'p95')`), a join to metadata it doesn't store (team, cost centre, SKU price), or a scatter of one metric against another. Use `max` per bucket as the peak proxy and scale by constants for price. Ship anything that needs joins to the SQL path (chapter 17).

---

## 5. Lab setup

The lab generates the fleet in §1 as 14 days of 1-minute data (723 series, about 14.6 M points), writes Whisper files directly, and serves them with the stock Graphite image. Every service has one problem planted on purpose. The tasks find them.

```bash
cd gpu-observability/labs/graphite-capacity
```

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
```

```bash
python generate_fleet.py          # ~2-3 min, writes data/whisper/
```

```bash
docker compose up -d              # Graphite on http://localhost:8080
```

```bash
python gq.py 'groupByNode(gpu.prod.*.*.*.sm_active, 2, "average")' --from -7d
```

`gq.py` prints one row per series with `n / avg / min / max / last`. That is enough to read every answer below without Grafana. `pytest` runs the model unit tests and every solution in this chapter as an integration test (14 checks). The lab [README](labs/graphite-capacity/README.md) has details.

Try each task before opening its solution. Write your Q1–Q5 first.

---

## 6. Ten capacity tasks with solutions

### Task 1 — Inventory: are all 80 GPUs reporting?

> *Finance:* "We pay for 80 GPUs. Are we getting 80?"

Translate: Q1 fleet, then service · Q2 across GPUs, per minute · Q3 count · Q4 last 6 h · Q5 one line.

<details markdown="1"><summary>Solution</summary>

```
sumSeries(isNonNull(gpu.prod.*.*.*.util))                          # fleet: GPUs reporting per minute
groupByNode(isNonNull(gpu.prod.*.*.*.util), 2, "sum")              # per service
```

Run over `-6h`: the fleet line sits at **79**. Per service, every row says 8 except `ocr = 7`. Narrow it down with `aliasByNode(averageBelow(isNonNull(gpu.prod.ocr.*.*.util), 0.5), 4)`, which keeps the GPUs that reported for less than half of the window: **`gpu5`**. It stopped reporting 36 hours ago. Chapter 07 says check the kernel log for XID 79 (fell off the bus). That makes it an RMA, not a dashboard bug.

Three traps this task is built to catch:

- `countSeries(gpu.prod.*.*.*.util)` over `-14d` returns **80**. The dead GPU's series exists in the window, so it is counted. Existence and liveness are different questions.
- The newest point of `sumSeries(isNonNull(…))` reads **0**. The current minute has not been written yet. In production carbon's cache and scrape lag make the last bucket routinely empty. The same trap breaks `currentBelow(isNonNull(…), 0.5)`: it returns all 8 ocr GPUs, because every one of them has an empty newest bucket. Never alert on the last point. Evaluate `until=-2min`, use a window statistic (`averageBelow`), or wrap in `keepLastValue(x, 2)`.
- `transformNull(…, 0)` in a utilization panel shows the dead GPU as 0 % busy. It lowers the average and never pages anyone.

PromQL equivalent: `count(DCGM_FI_DEV_GPU_UTIL)` with the staleness window handling the "dead" part. Graphite has no staleness, so you build it yourself.

</details>

### Task 2 — "What is our real utilization?"

> *VP:* "The slide says 46 % GPU utilization. Is that true?"

Translate: Q1 fleet, then service · Q2 across GPUs then along time · Q3 mean (it's a "how much did we use" question) · Q4 7 d · Q5 one number per service, two metrics side by side.

<details markdown="1"><summary>Solution</summary>

```
averageSeries(gpu.prod.*.*.*.util)                                 # the slide number
averageSeries(gpu.prod.*.*.*.sm_active)                            # the honest-ish number
divideSeriesLists(groupByNode(gpu.prod.*.*.*.util, 2, "average"),
                  groupByNode(gpu.prod.*.*.*.sm_active, 2, "average"))   # how much util over-claims, per service
```

| Service | `util` avg | `sm_active` avg | util ÷ sm |
|---|---|---|---|
| **fleet** | **46.1 %** | **32.5 %** | 1.4 |
| image-gen | 90.0 | 26.0 | **3.5** |
| chat-llm | 68.3 | 47.2 | 1.5 |
| finetune | 95.0 | 78.1 | 1.2 |
| recsys-rank | 83.9 | 74.0 | 1.1 |
| research-nb | 1.1 | 1.2 | — |

Both numbers are "true". They measure different things (chapter 00, model 2). `util` counts a GPU as busy if *any* kernel ran during the sample. `image-gen` launches tiny kernels at batch size 1 back to back, so `util` reads 90 % while only a quarter of the SMs have work. The honest VP answer: **"about a third of our GPU compute is doing work, and image-gen is the biggest gap between how busy it looks and how busy it is."**

The `divideSeriesLists` works because both `groupByNode` outputs list services in the same order. Check with `countSeries` on both sides when adapting it.

PromQL: `avg(DCGM_FI_PROF_SM_ACTIVE)` and `avg by (service)(…)`.

</details>

### Task 3 — Who is holding GPUs and not using them, and what does it cost?

> *Finance:* "Give me the list of idle GPUs and the monthly bill for them."

Translate: Q1 GPU · Q2 along time per GPU (30-minute smoothing), then a fraction of time · Q3 fraction-of-time *idle while allocated* · Q4 7 d · Q5 a list of offenders, then a fleet total in GPUs.

<details markdown="1"><summary>Solution</summary>

The first draft most people write:

```
aliasByNode(maximumBelow(movingAverage(gpu.prod.*.*.*.sm_active, "30min"), 5), 2, 4)
```

"GPUs whose 30-minute average never exceeded 5 % all week." It returns 8 GPUs: `research-nb.gpu2–7` and `rerank.gpu6–7`. The rerank pair is **wrong**: `allocated = 0`, so they are free capacity in the service's node, not waste. Charging rerank for them would be a fight you deserve to lose.

The right question needs two metrics per GPU, so use `applyByNode` at node 4 (per GPU) with the mask idiom:

```
aliasByNode(
  averageAbove(
    applyByNode(gpu.prod.*.*.*.sm_active, 4,
      "multiplySeries(%.allocated, isNonNull(removeAboveValue(movingAverage(%.sm_active, '30min'), 5)))",
      "%.held_idle"),
    0.5),
  2, 4)
```

Inside-out: for each GPU prefix `%`, a mask that is 1 while the 30-min average is ≤ 5 %, times `allocated` = **1 while held and idle**. Averaged over the window that is the fraction of the week the GPU was held idle. `averageAbove(…, 0.5)` lists the GPUs that spent more than half the week like that.

| GPU | Fraction of week held idle |
|---|---|
| research-nb gpu2–gpu7 | **1.00** (all week, every minute) |
| research-nb gpu0–gpu1 | 0.76 |
| batch-eval gpu0–gpu7 | 0.72 (nights and weekends) |

Fleet total: wrap the same `applyByNode` in `sumSeries(…)` for **GPUs held-idle at each minute**. It averages **13.3** (min 6, max 16): 16.6 % of the fleet. 13.3 × $2.50 × 730 h ≈ **$24k/month**. `groupByNode(<same>, 2, "sum")` splits it: research-nb 7.5, batch-eval 5.75.

The fixes differ, so the list matters more than the total. Research notebooks need an idle reaper (cull kernels after N minutes at < 5 %). batch-eval needs a queue that releases GPUs between jobs. Either one is a policy change, not a purchase.

PromQL: `avg_over_time(((avg_over_time(DCGM_FI_PROF_SM_ACTIVE[30m]) <= bool 0.05) * on(gpu) gpu_allocated)[7d:1m])`, where `gpu_allocated` is your 0/1 allocation metric. The `on(gpu)` match is what `applyByNode` is emulating.

</details>

### Task 4 — Memory: which services are one batch away from OOM?

> *chat-llm and finetune owners:* "We're memory-bound, we need bigger GPUs."

Translate: Q1 service, but the risk is **per GPU** · Q2 across GPUs at each point · Q3 **max** (an OOM happens on one GPU, never on the average) · Q4 1 d · Q5 one number per service.

<details markdown="1"><summary>Solution</summary>

```
groupByNode(asPercent(gpu.prod.*.*.*.fb_used_mib, gpu.prod.*.*.*.fb_total_mib), 2, "max")      # worst GPU
groupByNode(asPercent(gpu.prod.*.*.*.fb_used_mib, gpu.prod.*.*.*.fb_total_mib), 2, "average")  # typical GPU
```

`asPercent` with two equal-length lists divides pairwise (`fb_used` of gpuN ÷ `fb_total` of gpuN). That gives an 80-series per-GPU percentage, then a per-service max or average. The service-level ratio of sums can also be written per group:

```
applyByNode(gpu.prod.*.*.*.fb_used_mib, 2,
  "asPercent(sumSeries(%.*.*.fb_used_mib), sumSeries(%.*.*.fb_total_mib))", "%.fb_pct")
```

| Service | Worst GPU | Average GPU | Reading |
|---|---|---|---|
| finetune | **97.0 %** | 85.6 % | Rank 0 holds optimizer extras; it OOMs first, and the average hides it |
| chat-llm | 92.3 % | 92.0 % | vLLM pre-allocates `gpu_memory_utilization=0.9` for KV cache. **Flat by design; says nothing about load** |
| asr | 45 % | 45 % | Fine |
| rerank | 20 % | 15 % | The average is pulled down by the two unallocated GPUs |

Neither service needs a bigger GPU on this evidence. finetune needs rank-0 memory balanced (ZeRO / FSDP sharding of optimizer state). chat-llm's real memory signal is KV-cache usage and preemptions from vLLM's own metrics (chapter 14), not `fb_used`.

PromQL: `max by (service)(DCGM_FI_DEV_FB_USED / (DCGM_FI_DEV_FB_USED + DCGM_FI_DEV_FB_FREE))`.

</details>

### Task 5 — asr says it is GPU-bound. Is it?

> *asr owner:* "p99 breaches the SLO every afternoon. We need more GPUs."

Translate: Q1 GPU within one service · Q2 across GPUs per point, then along time · Q3 spread (range/stddev) and the max · Q4 7 d · Q5 the hottest GPU, plus utilization *at the moments the SLO breaks*.

<details markdown="1"><summary>Solution</summary>

Start fleet-wide: which services have the most uneven GPUs?

```
highestAverage(groupByNode(gpu.prod.*.*.*.sm_active, 2, "stddev"), 3)
```

→ `asr` 10.2, `rerank` 5.8, `research-nb` 2.0. The `rerank` value is the unallocated-GPU artefact again: two zeros inflate any spread statistic. Exclude them with the `allocated` mask, or remember they exist.

Then find the culprit inside asr, and ask what the service looked like when the SLO broke:

```
aliasByNode(highestAverage(gpu.prod.asr.*.*.sm_active, 2), 4)
asPercent(maxSeries(gpu.prod.asr.*.*.sm_active), averageSeries(gpu.prod.asr.*.*.sm_active))
removeBelowValue(multiplySeries(averageSeries(gpu.prod.asr.*.*.sm_active),
                                isNonNull(removeBelowValue(svc.asr.latency_p99_ms, 1500))), 1)
```

- `gpu3` averages **65.5 %** while its seven siblings sit at **35 %**. The hottest GPU runs at **171 %** of the service average on average, and 214 % at worst.
- p99 is above 1500 ms for **1,562 minutes** of the week (~3.7 h every afternoon).
- During exactly those minutes, the **service-average SM activity is 56–62 %**.

asr is not short of GPUs. It is short of *routing*. Sticky sessions (or a hash on a skewed key) pin a big share of traffic onto gpu3, which saturates while 7 GPUs have ~40 % headroom. Buying 8 more GPUs would leave gpu3 just as overloaded. Fix the load balancer (least-outstanding-requests), then re-measure. A service is capped by its hottest GPU, and its cold GPUs are hidden headroom.

`mostDeviant(gpu.prod.asr.*.*.sm_active, 1)` also finds gpu3. It is the function to reach for when you don't know whether the outlier is high or low (a training straggler is *low*, chapter 15).

PromQL: `stddev by (service)(DCGM_FI_PROF_SM_ACTIVE)`, `topk(1, …)`.

</details>

### Task 6 — Is throttling stealing capacity?

> *On-call:* "recsys-rank latency degrades every afternoon but utilization looks *higher*, not lower."

Translate: Q1 GPU, then host (the cooling domain) · Q2 along time (fraction of time throttled), then across GPUs by host · Q3 fraction-of-time and clock deficit · Q4 7 d · Q5 offenders + a "GPUs lost" number.

<details markdown="1"><summary>Solution</summary>

```
aliasByNode(highestAverage(gpu.prod.*.*.*.clock_throttled, 10), 2, 4)    # which GPUs, how often
groupByNode(gpu.prod.*.*.*.clock_throttled, 3, "average")                 # by host: is it the box?
highestMax(groupByNode(gpu.prod.*.*.*.temp_c, 3, "max"), 3)               # hottest hosts
sumSeries(scale(offset(gpu.prod.recsys-rank.*.*.sm_clock_mhz, -1980), -0.000505))   # GPUs-worth lost
```

- All 8 GPUs of `recsys-rank` are throttled **33 %** of the time (8 h every afternoon). Every other GPU: 0.
- By host, only `gpu-node-06` lights up, with peak temperature **93.8 °C**. All 8 GPUs on one host is a chassis or rack-cooling problem (hot aisle, failed fan, blocked inlet), not 8 bad GPUs.
- The last query computes Σ (1 − clock/1980) across the 8 GPUs, which is "GPU-equivalents of clock lost". Inside-out: `offset(…, -1980)` gives clock − 1980 (≤ 0), and `scale(…, -1/1980)` turns it into the lost fraction. It averages **0.77** GPUs and peaks at **2.4** GPUs during the throttled hours.

Why utilization went *up*: at 1410 MHz instead of 1980, the same work keeps the SMs busy ~40 % longer. `sm_active` rises from ~66 % to **~92 %** (recsys p95 = 94 % in task 7). Throttling is invisible in, or even inverted by, utilization metrics. You only see it in clocks and throttle reasons. If this service's owner asked for more GPUs based on its p95, they would be buying hardware to compensate for a facilities ticket.

Caveat: the clock-deficit formula only holds while the GPU is busy. Idle GPUs drop to ~345 MHz on purpose. For a mixed fleet, multiply by the throttle mask first: `multiplySeriesLists(<deficit per GPU>, gpu.prod.*.*.*.clock_throttled)`.

PromQL has no bitwise operators either, so decode the `CLOCK_THROTTLE_REASONS` bitmask in the exporter or a recording pipeline into a 0/1 series, as the lab does. Then it is `avg by (Hostname)(gpu_clock_throttled)`.

</details>

### Task 7 — Peaks vs averages: who is bursty and who is full?

> *Capacity lead:* "Size each service. And tell me which ones we could share."

Translate: Q1 service · Q2 across GPUs first (service load per minute), then along time · Q3 **p95** for sizing, mean for comparison · Q4 7 d (one full weekly cycle) · Q5 one number per service.

<details markdown="1"><summary>Solution</summary>

```
nPercentile(groupByNode(gpu.prod.*.*.*.sm_active, 2, "average"), 95)
aggregateLine(groupByNode(gpu.prod.*.*.*.sm_active, 2, "average"), "average")
```

`nPercentile` collapses each service's 7 days into one value (a flat line). `aggregateLine` does the same for the mean and puts the value in the series name, which is handy in a legend.

| Service | Mean | p95 | p95 ÷ mean | Shape |
|---|---|---|---|---|
| embed | 14.7 | **87.9** | **6.0** | Idle all day, saturated 2 h a night. Classic pooling candidate |
| research-nb | 1.2 | 6.4 | 5.2 | Idle (task 3) |
| batch-eval | 19.5 | 70.5 | 3.6 | Business hours only |
| chat-llm | 47.2 | 72.6 | 1.5 | Diurnal, growing (task 9) |
| ocr | 15.0 | 24.0 | 1.6 | Low |
| asr | 38.8 | 60.2 | 1.6 | Low on average; capped by gpu3 (task 5) |
| rerank | 9.8 | 13.6 | 1.4 | Low |
| recsys-rank | 74.0 | **94.4** | 1.3 | Inflated by throttling (task 6). Fix cooling before believing it |
| finetune | 78.1 | 82.9 | 1.1 | Flat and full. Training should be |
| image-gen | 26.0 | 30.2 | 1.2 | Low SM, high `util` (task 2) |

Order matters here. `nPercentile(groupByNode(…, "average"), 95)` is "the p95 minute of the service's average GPU". Reversing it, `groupByNode(nPercentile(gpu.prod.*.*.*.sm_active, 95), 2, "average")`, is "the average of each GPU's own p95". That is always ≥ the first and overstates the service peak, because the GPUs' peaks don't all land on the same minute.

Size on p95 (or p99 for latency-critical services), not the mean. A high p95-to-mean ratio means *share*, not *buy*. Task 10 turns that into numbers.

PromQL: `quantile_over_time(0.95, avg by (service)(DCGM_FI_PROF_SM_ACTIVE)[7d:1m])`.

</details>

### Task 8 — chat-llm: how much traffic can 8 GPUs actually serve?

> *chat-llm owner:* "We need 8 more GPUs." *You:* "At what traffic does the SLO break?"

Translate: Q1 service · Q2 along time, two metrics joined at each minute · Q3 throughput **at the moments** p99 > SLO, plus throughput per busy GPU · Q4 14 d (to include the incident) · Q5 a few numbers that become a capacity model.

<details markdown="1"><summary>Solution</summary>

When did the SLO (p99 ≤ 1500 ms) break, and what were throughput and utilization at that moment? Apply the mask idiom twice:

```
removeBelowValue(svc.chat-llm.latency_p99_ms, 1500)                       # when
removeBelowValue(multiplySeries(perSecond(svc.chat-llm.tokens_out),
                                isNonNull(removeBelowValue(svc.chat-llm.latency_p99_ms, 1500))), 1)
removeBelowValue(multiplySeries(averageSeries(gpu.prod.chat-llm.*.*.sm_active),
                                isNonNull(removeBelowValue(svc.chat-llm.latency_p99_ms, 1500))), 1)
```

And the healthy side, where p99 stayed within SLO:

```
removeBelowValue(multiplySeries(perSecond(svc.chat-llm.tokens_out),
                                isNonNull(removeAboveValue(svc.chat-llm.latency_p99_ms, 1500))), 1)
```

And the unit of work per unit of capacity:

```
divideSeries(perSecond(svc.chat-llm.tokens_out), scale(sumSeries(gpu.prod.chat-llm.*.*.sm_active), 0.01))
```

`scale(sumSeries(sm_active), 0.01)` converts "sum of percentages" into "number of fully-busy GPUs". Dividing tokens/s by it gives **tokens/s per busy GPU**.

| Measurement | Lab result |
|---|---|
| SLO breach | **40 minutes**, once: day 10, 15:00–15:40 (a traffic spike) |
| Throughput during breach | 17.3k–19.5k tokens/s |
| Service SM active during breach | **87.6–90.2 %** |
| Highest throughput with p99 in SLO | 16.8k tokens/s |
| Tokens/s per busy GPU | **≈ 2,600** (2.3k–2.9k minute to minute), flat across 14 days |

That flat 2,600 is the most useful number in the task: throughput scales linearly with SM activity, so the GPU really is the bottleneck here (unlike asr). The capacity model is three lines:

```
SLO breaks at  ≈ 85-88 % SM active        → plan to a ceiling of 80 %
capacity/GPU  = 2,600 × 0.80 ≈ 2,080 tokens/s
8 GPUs        ≈ 16.6k tokens/s at the ceiling; today's 10-min peak is 15.8k  → ~95 % of planned capacity
```

The owner is right that they need GPUs, but 8 is a guess. Task 9 computes how many, and by when.

`perSecond` (like `nonNegativeDerivative`) handles counter resets. Pass `maxValue` if the counter can wrap. The `removeBelowValue(…, 1)` turns masked-out zeros into nulls so `min`/`avg` ignore them.

</details>

### Task 9 — Growth and runway: when does chat-llm run out?

> *Procurement:* "H100 lead time is 6 weeks. Do we order now?"

Translate: Q1 service · Q2 across GPUs, then along time into daily peaks · Q3 trend (slope) of the daily peak; week-over-week ratio · Q4 14 d · Q5 a line + one date.

<details markdown="1"><summary>Solution</summary>

Who is growing? Compare this week to last week for every service in one expression:

```
applyByNode(gpu.prod.*.*.*.sm_active, 2,
  "asPercent(summarize(averageSeries(%.*.*.sm_active), '7d', 'average', true),
             summarize(timeShift(averageSeries(%.*.*.sm_active), '7d'), '7d', 'average', true))",
  "%.wow")
```

Over `from=-7d`, each `summarize(…, '7d', …, true)` collapses to one weekly mean. `timeShift(…, '7d')` fetches the same window one week earlier. Result: **chat-llm 105.9 %**, every other service 100.0 ± 0.2. One service is growing at about **0.8 %/day**. Comparing whole weeks matters: day-over-day would flag batch-eval every Monday.

Now the trend in peaks, which is what capacity has to cover:

```
summarize(averageSeries(gpu.prod.chat-llm.*.*.sm_active), "1d", "max", true)                       # daily peak
linearRegression(summarize(averageSeries(gpu.prod.chat-llm.*.*.sm_active), "1d", "max", true))     # naive fit
linearRegression(removeAboveValue(summarize(averageSeries(gpu.prod.chat-llm.*.*.sm_active),
                                            "1d", "max", true), 85))                               # robust fit
```

Daily peaks: 68.4, 68.6, 69.3, … 73.2, **90.2**, 74.4, 74.9, 75.7. Day 10 is the incident from task 8.

| Fit | Slope (pts/day) | Fitted today | Days until 80 % ceiling |
|---|---|---|---|
| Naive (incident included) | 0.83 | 78.4 | **~2** |
| Robust (outlier removed) | **0.58** | **75.5** | **~8** |

`linearRegression` returns the fitted line, not the slope. Read the slope as (last − first) / (days − 1) from the JSON, or fetch two points. One outlier day moved the answer from "8 days" to "2 days". Always look at the points behind a fit before you quote it.

Turn it into GPUs with task 8's model. Peak demand is 15.8k tok/s, growing 0.8 %/day:

```
in 30 days:  15.8k × 1.008^30 ≈ 20.1k tok/s  ÷ 2,080 ≈  9.7 → 10 GPUs  (+2)
in 90 days:  15.8k × 1.008^90 ≈ 32.4k tok/s  ÷ 2,080 ≈ 15.6 → 16 GPUs  (+8, a second node)
```

Answer for procurement: the 80 % ceiling is ~8 days out and the hardware is 6 weeks out, so **the next 2 GPUs must come from inside the fleet now** (task 10). Order one more node for the 90-day horizon. The owner's "8 more" is right for the quarter and wrong for this month.

`holtWintersForecast(x, '7d', '1d')` extrapolates with daily seasonality and is better than a straight line for diurnal services, but it needs a full bootstrap week before the range. Keep `linearRegression` for the slope you report and Holt-Winters for the dashboard.

PromQL: `predict_linear(max_over_time(avg(…)[1d:])[14d:1d], 30*86400)`, which has the same outlier sensitivity.

</details>

### Task 10 — Showback and pooling: can we stop buying for a quarter?

> *VP:* "Before we buy anything: what are we paying for, what are we using, and what could we consolidate?"

Translate: Q1 service and fleet · Q2 across GPUs then along time (GPU-hours); for pooling, sum across services *first*, then percentile · Q3 sum (allocated hours), weighted sum (used hours), p95 of the pooled sum · Q4 7 d · Q5 a table.

<details markdown="1"><summary>Solution</summary>

GPU-hours per week. Average the per-minute sum over the week, then multiply by 168 h:

```
scale(summarize(groupByNode(gpu.prod.*.*.*.allocated, 2, "sum"), "7d", "average", true), 168)   # held
scale(summarize(groupByNode(gpu.prod.*.*.*.sm_active, 2, "sum"), "7d", "average", true), 1.68)  # used (×168 ÷ 100)
```

| | GPU-h held / week | GPU-h used (SM-weighted) | Used ÷ held | $ held / week |
|---|---|---|---|---|
| **fleet** | **13,068** | **4,352** | **33 %** | **$32.7k** |
| finetune | 1,344 | 1,049 | 78 % | $3.4k |
| recsys-rank | 1,344 | 994 | 74 % | $3.4k |
| chat-llm | 1,344 | 635 | 47 % | $3.4k |
| asr | 1,344 | 522 | 39 % | $3.4k |
| image-gen | 1,344 | 349 | 26 % | $3.4k |
| batch-eval | 1,344 | 262 | 20 % | $3.4k |
| embed | 1,344 | 197 | 15 % | $3.4k |
| ocr | 1,308 | 196 | 15 % | $3.3k |
| rerank | 1,008 | 131 | 13 % | $2.5k |
| research-nb | 1,344 | 17 | **1 %** | $3.4k |

Held hours: 13,068 rather than 13,440 (80 × 168). That is 2 unallocated rerank GPUs plus the dead ocr GPU. Leave `summarize` at its default `sum` and each bucket holds the sum of 10,080 one-minute samples (GPU-minutes), so after `× 168` every number is off by four orders of magnitude.

Now pooling. embed, rerank and ocr are low on average, and embed is busy at night while the other two are busy by day. What would they need as one shared pool (MIG/MPS or co-scheduled on shared nodes)?

```
nPercentile(scale(sumSeries(gpu.prod.{embed,rerank,ocr}.*.*.sm_active), 0.01), 95)                 # p95 of the pooled load
sumSeries(nPercentile(scale(groupByNode(gpu.prod.{embed,rerank,ocr}.*.*.sm_active, 2, "sum"), 0.01), 95))   # sum of separate p95s
maxSeries(scale(sumSeries(gpu.prod.{embed,rerank,ocr}.*.*.fb_used_mib), 0.00001226))               # pooled memory, in GPUs (÷ 81559)
```

| | Busy-GPU equivalents at p95 | GPUs at a 70 % target |
|---|---|---|
| Sized separately (sum of p95s: embed 7.0 + ocr 1.9 + rerank 1.1) | 10.0 | 15 |
| **Pooled (p95 of the sum)** | **8.0** | **12** |
| Today | — | **24** slots |
| Memory check: pooled peak HBM | 5.6 GPUs' worth | fits |

Pooling frees **12 GPUs**. Even sizing each service on its own frees 9. The 2-GPU gap between the two rows is the §4.1 "peaks don't add" effect, measured.

</details>

---

## 7. The capacity review one-pager

Put together, the ten queries produce a decision table. This is what goes to the VP. The queries go in the appendix.

| Finding (task) | Evidence | Action | GPUs |
|---|---|---|---|
| ocr gpu5 dead 36 h (1) | 79/80 reporting | RMA; drain node until replaced | −1 until fixed |
| Real utilization is 33 %, not 46 % (2) | `sm_active` vs `util` | Report `sm_active` from now on; image-gen batching ticket | — |
| research-nb: 6 GPUs idle 100 % (3) | held-idle mask | Idle reaper + shared notebook pool on 2 GPUs | **+6** |
| batch-eval idle 72 % of the week (3, 10) | held-idle; 20 % used | Move to a job queue that releases GPUs | **+4** (conservative) |
| finetune rank 0 at 97 % HBM (4) | worst-GPU max | Shard optimizer state; not a purchase | — |
| asr p99 breaches at 60 % avg SM (5) | gpu3 at 171 % of mean | Fix routing; re-measure before any purchase | — |
| gpu-node-06 throttles 8 h/day (6) | 33 % throttled, 93.8 °C | Facilities ticket; recovers ~0.8 avg / 2.4 peak GPUs | (+0.8) |
| embed/rerank/ocr pool (7, 10) | p95 of sum 8.0 | Consolidate onto 12 GPUs | **+12** |
| chat-llm: ceiling in ~8 days (8, 9) | 0.58 pts/day, 2,080 tok/s/GPU | Give +2 now from the reclaimed pool; order 1 node for Q+1 | **−2 now, −8 in 90 d** |

Net: about **22 GPUs** can be reclaimed against **2** needed this month. The fleet does not need a purchase this quarter, and it does need one node ordered for next quarter. The reclaimed 20 GPUs (~$36k/month) are either returned to the cloud or become the buffer that makes the next forecast miss survivable. Choose which on purpose.

---

## 8. Running this in production

**Pre-aggregate what you query often.** `gpu.prod.*.*.*.sm_active` is 80 series here. At 10,000 GPUs it is 10,000 Whisper files read per panel refresh. Use `carbon-aggregator` rules to write the service rollups at ingest:

```
# aggregation-rules.conf: output <frequency> = method input
gpu.prod.<service>.all.sm_active.avg (60) = avg gpu.prod.<service>.*.*.sm_active
gpu.prod.<service>.all.gpus_reporting (60) = count gpu.prod.<service>.*.*.util
```

Dashboards then read 10 series instead of 10,000. Keep the per-GPU series for drill-down.

**Alerting.** Graphite has no rule engine. Grafana alerting on a Graphite datasource is the usual answer. Alert on masks and fractions: "`held_idle` > 0.95 for 24 h" is a ticket, and "`sumSeries(isNonNull(…))` < expected for 10 min" is a page. Evaluate with `until=-2min` (task 1).

**Cost of functions.** `applyByNode` evaluates its template once per group, which is fine for 80 GPUs and slow for 10,000 (use per-host prefixes). `percentileOfSeries` and `mostDeviant` hold all input series in memory. `holtWinters*` fetch an extra bootstrap week.

**Migrating to PromQL.** Every task maps cleanly except the ones that rely on positional pairing (`divideSeriesLists`, `asPercent(list, list)`). In PromQL they become label matching (`/ on(gpu)`), which is more robust. Port those first. The `applyByNode` masks become `and on(...)` joins. `nPercentile` becomes `quantile_over_time`. `summarize(…, 'max')` becomes `max_over_time` with a subquery. Read [`sre-observability/10-query-layer.md` §2.11](../sre-observability/10-query-layer.md#211-m3ql--the-graphite-native-cousin-of-promql) for the full translation table and the semantic differences (`xFilesFactor`, percentile rank method).

**Data handling.** GPU telemetry carries no personal data. The `svc.*` metrics must stay that way: no user IDs, prompts or tenant names in metric paths. Paths are indexed, cached and shown on every dashboard, and in Graphite a high-cardinality path segment is a new file per value (chapter 08).

---

## 9. Review questions

1. `nPercentile(x, 95)` and `percentileOfSeries(x, 95)`: which reduces along time and which across series, and what is the output shape of each?
2. Why does `summarize(gpu.prod.asr.*.*.sm_active, '1d')` return numbers in the thousands?
3. `countSeries` says 80 and `sumSeries(isNonNull(…))` says 79. Which one answers "how many GPUs are working", and why does the other disagree?
4. Write the mask that is 1 while a GPU is allocated and its 30-minute average SM activity is ≤ 5 %. Why multiply by `allocated` instead of filtering on it?
5. A service's p95 SM activity is 94 % and its owner asks for more GPUs. Which two metrics do you check before agreeing? (Task 6.)
6. Why is "p95 of the pooled sum" smaller than "sum of the p95s", and when would they be equal?
7. `linearRegression` over 14 daily peaks says the ceiling is 2 days away. What do you check before forwarding that to procurement?
8. You divide two globbed lists with `divideSeriesLists`. What property of the two lists makes the result correct, and what change to the naming scheme would silently break it?

<details markdown="1"><summary>Answers</summary>

1. `nPercentile` reduces along time per series: one flat line per input series. `percentileOfSeries` reduces across series at each timestamp: a single varying series.
2. `summarize` defaults to `sum`. Over 1-minute data a daily bucket sums ~1440 percentages. Pass `'average'` (or `'max'`).
3. `sumSeries(isNonNull(…))`: it counts series with a point at each minute. `countSeries` counts series that exist anywhere in the window, so a GPU that died yesterday still counts over a 14-day range.
4. `multiplySeries(%.allocated, isNonNull(removeAboveValue(movingAverage(%.sm_active, '30min'), 5)))` inside `applyByNode(…, 4, …)`. Multiplying keeps the result a 0/1 time series you can average (fraction of time) and sum (GPUs now). A filter would drop whole series and lose the time dimension.
5. `clock_throttled` (or throttle reasons) and `sm_clock_mhz`. Throttled GPUs run longer for the same work, which raises `sm_active`. Also check per-GPU spread (task 5): a hot GPU inflates a service's peak.
6. Peaks of different services fall at different times, so the pooled load's p95 is lower than the sum of the individual p95s. They are equal only when the peaks coincide (perfectly correlated load).
7. The points behind the fit. One incident-day outlier can double the slope. Refit with `removeAboveValue` or a robust statistic, and compare with week-over-week growth.
8. Both lists must sort into the same order with the same length: paths identical up to the last node. Adding a segment to one metric's path (say, a MIG instance id on `fb_used_mib` only) breaks the pairing with no error. Check `countSeries` on both sides, or prefer per-group `applyByNode`.

</details>
