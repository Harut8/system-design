# Lab: Graphite for GPU capacity management (`../../18-graphite-query-language-for-gpu-capacity.md`)

A synthetic 80-GPU fleet (10 services × 8 H100, 14 days at 1-minute resolution) in Whisper files,
served by the stock Graphite image. Every service has one capacity problem planted on purpose,
and the ten tasks in chapter 18 find them with Graphite queries.

**Status: rung 2 — implemented.** Every solution in the chapter is checked by `test_tasks.py`
(14 checks). Those checks were run against graphite-web 1.1.10, the version the Docker image
ships. The 9 model unit tests in `test_fleet.py` need nothing but Python.

## Run it

Needs Python 3.10+ and Docker.

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
```

```bash
python generate_fleet.py              # 723 series, ~2-3 min; window ends "now"
```

```bash
docker compose up -d                  # Graphite UI + render API on http://localhost:8080
```

```bash
python gq.py 'groupByNode(gpu.prod.*.*.*.sm_active, 2, "average")' --from -7d --sort avg
```

```bash
pytest -v                             # unit tests always; integration tests once Graphite is up
```

The render API takes relative times (`from=-7d`), so generate the data right before you query
it. If you come back a day later, re-run `generate_fleet.py`. Graphite picks up the new files
without a restart. `GRAPHITE_URL` points `gq.py` and the tests at another Graphite.

Graphite's own UI at http://localhost:8080 (the Composer) is enough to graph any target. Add
it as a Graphite datasource in Grafana if you want dashboards.

## Files

| File | What it is |
|---|---|
| `fleet.py` | The fleet model: pure functions, one per service, plus the list of planted facts (`DEAD_GPU`, `HOT_GPU`, `UNALLOCATED`, `SPIKE_DAY`) |
| `generate_fleet.py` | Writes the model to Whisper files (`data/whisper/`, gitignored). Deterministic for a given `--seed` and `--end` |
| `gq.py` | Stdlib render-API client: one target in, `n / avg / min / max / last` per series out |
| `test_fleet.py` | The planted problems exist in the model (no Graphite needed) |
| `test_tasks.py` | Each chapter solution, as a query plus an assertion on what it must find |
| `docker-compose.yml` | `graphiteapp/graphite-statsd`, bound to localhost, mounting `data/whisper` |

## Metric layout

```
gpu.prod.<service>.<host>.<gpu>.<metric>      metric ∈ util, sm_active, fb_used_mib, fb_total_mib,
 0    1      2        3     4      5                   power_w, temp_c, sm_clock_mhz,
                                                       clock_throttled (0/1), allocated (0/1)
svc.chat-llm.tokens_out        (counter)
svc.chat-llm.latency_p99_ms
svc.asr.latency_p99_ms
```

## What this is not

The numbers come from a model, not from hardware. The shapes are realistic (diurnal load, a
queueing knee, a vLLM KV-cache pre-allocation, a throttled rack), but the constants were picked
to make each problem findable, not measured. Say "on a simulated fleet" when you quote them.
The lab Graphite has no authentication. It binds to 127.0.0.1 only, so keep it that way.
