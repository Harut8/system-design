"""Integration tests: every solution query in chapter 18 finds its planted problem.

Needs the lab Graphite running with freshly generated data (see README). Skips otherwise.
Each entry is (task, target, from, check); `check` receives {series name: summary dict}.
"""

from __future__ import annotations

import urllib.error

import pytest

import gq

HELD_IDLE = (
    "applyByNode(gpu.prod.*.*.*.sm_active, 4, "
    "\"multiplySeries(%.allocated, isNonNull(removeAboveValue(movingAverage(%.sm_active, '30min'), 5)))\", "
    '"%.held_idle")'
)
CHAT_SM = "averageSeries(gpu.prod.chat-llm.*.*.sm_active)"
BREACH = "isNonNull(removeBelowValue(svc.chat-llm.latency_p99_ms, 1500))"
POOL = "gpu.prod.{embed,rerank,ocr}.*.*.sm_active"


def one(rows: dict) -> dict:
    assert len(rows) == 1, rows.keys()
    return next(iter(rows.values()))


def check_inventory(rows):
    assert round(one(rows)["max"]) == 79  # 80 GPUs, ocr gpu5 fell off the bus


def check_inventory_by_service(rows):
    counts = {name: round(r["max"]) for name, r in rows.items()}
    assert counts.pop("ocr") == 7 and set(counts.values()) == {8}


def check_util_vs_sm(rows):
    ratio = {name.split(",")[0].removeprefix("divideSeries("): r["avg"] for name, r in rows.items()}
    assert max(ratio, key=ratio.get) == "image-gen" and ratio["image-gen"] > 3


def check_held_idle(rows):
    idle = {name for name, r in rows.items() if r["avg"] > 0.95}
    assert idle == {f"research-nb.gpu{i}" for i in range(2, 8)}
    assert not any(name.startswith("rerank") for name in rows)  # unallocated is not waste


def check_memory_max_vs_avg(rows):
    assert rows["finetune"]["avg"] > 96  # worst GPU; the service average reads ~86


def check_imbalance(rows):
    assert next(iter(rows)) == "gpu3"


def check_throttle_by_host(rows):
    throttled = {name for name, r in rows.items() if r["avg"] > 0.1}
    assert throttled == {"gpu-node-06"}


def check_burstiness(rows):
    p95 = {name.split("(")[1].split(",")[0]: r["avg"] for name, r in rows.items()}
    assert p95["embed"] > 80 and p95["rerank"] < 20


def check_capacity_at_breach(rows):
    r = one(rows)
    assert 35 <= r["n"] <= 45  # the 40-minute spike, nothing else
    assert 85 < r["min"] < 92  # SLO broke with service-average SM active in the high 80s


def check_tokens_per_busy_gpu(rows):
    assert 2_500 < one(rows)["avg"] < 2_700


def check_trend(rows):
    r = one(rows)
    slope_per_day = (r["last"] - r["min"]) / 13
    assert 0.4 < slope_per_day < 0.7
    assert 74 < r["last"] < 78


def check_wow(rows):
    wow = {name.split(".")[2]: r["avg"] for name, r in rows.items()}
    assert max(wow, key=wow.get) == "chat-llm" and 104 < wow["chat-llm"] < 108


def check_pooling(rows):
    assert 7 < one(rows)["avg"] < 9  # GPUs busy at the pooled p95


def check_sum_of_p95s(rows):
    assert 9 < one(rows)["avg"] < 11


TASKS = [
    ("1-inventory", "sumSeries(isNonNull(gpu.prod.*.*.*.util))", "-6h", check_inventory),
    (
        "1-by-service",
        'groupByNode(isNonNull(gpu.prod.*.*.*.util), 2, "sum")',
        "-6h",
        check_inventory_by_service,
    ),
    (
        "2-util-vs-sm",
        (
            'divideSeriesLists(groupByNode(gpu.prod.*.*.*.util, 2, "average"), '
            'groupByNode(gpu.prod.*.*.*.sm_active, 2, "average"))'
        ),
        "-7d",
        check_util_vs_sm,
    ),
    ("3-held-idle", f"aliasByNode(averageAbove({HELD_IDLE}, 0.5), 2, 4)", "-7d", check_held_idle),
    (
        "4-memory-worst-gpu",
        'groupByNode(asPercent(gpu.prod.*.*.*.fb_used_mib, gpu.prod.*.*.*.fb_total_mib), 2, "max")',
        "-1d",
        check_memory_max_vs_avg,
    ),
    ("5-imbalance", "aliasByNode(highestAverage(gpu.prod.asr.*.*.sm_active, 1), 4)", "-7d", check_imbalance),
    (
        "6-throttle-host",
        'groupByNode(gpu.prod.*.*.*.clock_throttled, 3, "average")',
        "-7d",
        check_throttle_by_host,
    ),
    (
        "7-burstiness",
        'nPercentile(groupByNode(gpu.prod.*.*.*.sm_active, 2, "average"), 95)',
        "-7d",
        check_burstiness,
    ),
    (
        "8-sm-at-breach",
        f"removeBelowValue(multiplySeries({CHAT_SM}, {BREACH}), 1)",
        "-14d",
        check_capacity_at_breach,
    ),
    (
        "8-tokens-per-busy-gpu",
        "divideSeries(perSecond(svc.chat-llm.tokens_out), scale(sumSeries(gpu.prod.chat-llm.*.*.sm_active), 0.01))",
        "-14d",
        check_tokens_per_busy_gpu,
    ),
    (
        "9-trend",
        f'linearRegression(removeAboveValue(summarize({CHAT_SM}, "1d", "max", true), 85))',
        "-14d",
        check_trend,
    ),
    (
        "9-wow",
        (
            "applyByNode(gpu.prod.*.*.*.sm_active, 2, "
            "\"asPercent(summarize(averageSeries(%.*.*.sm_active), '7d', 'average', true), "
            "summarize(timeShift(averageSeries(%.*.*.sm_active), '7d'), '7d', 'average', true))\", "
            '"%.wow")'
        ),
        "-7d",
        check_wow,
    ),
    ("10-pooled-p95", f"nPercentile(scale(sumSeries({POOL}), 0.01), 95)", "-7d", check_pooling),
    (
        "10-sum-of-p95s",
        f'sumSeries(nPercentile(scale(groupByNode({POOL}, 2, "sum"), 0.01), 95))',
        "-7d",
        check_sum_of_p95s,
    ),
]


@pytest.fixture(scope="session", autouse=True)
def graphite_up():
    try:
        gq.render("gpu.prod.chat-llm.*.gpu0.util", "-10min")
    except (urllib.error.URLError, OSError):
        pytest.skip(f"Graphite not reachable at {gq.GRAPHITE_URL}; see README")


@pytest.mark.parametrize("task,target,frm,check", TASKS, ids=[t[0] for t in TASKS])
def test_solution_finds_planted_problem(task, target, frm, check):
    check(gq.summaries(target, frm))
