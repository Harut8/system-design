"""Synthetic GPU fleet model: 10 services x 8 H100 GPUs, 14 days at 1-minute resolution.

Pure functions, no I/O, so the planted problems can be unit-tested without Graphite.
`generate_fleet.py` writes these values to Whisper files that Graphite serves.

Naming scheme (dotted Graphite paths, positions are 0-indexed):

    gpu.prod.<service>.<host>.<gpu>.<metric>      e.g. gpu.prod.asr.gpu-node-04.gpu3.sm_active
    0   1    2         3      4     5

    svc.<service>.<metric>                        e.g. svc.chat-llm.latency_p99_ms

Every service has one problem planted on purpose. The tasks in chapter 18 find them.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime, timezone

STEP = 60  # seconds
DAYS = 14
FB_TOTAL_MIB = 81_559  # H100 SXM 80 GB as nvidia-smi reports it
MAX_CLOCK_MHZ = 1_980
TDP_W = 700
TOKENS_PER_GPU_AT_FULL_SM = 2_600  # chat-llm decode throughput at 100 % SM active

GPU_METRICS = (
    "util",  # DCGM_FI_DEV_GPU_UTIL, percent: "a kernel was resident"
    "sm_active",  # DCGM_FI_PROF_SM_ACTIVE x 100, percent: "SMs had a warp"
    "fb_used_mib",  # DCGM_FI_DEV_FB_USED
    "fb_total_mib",  # FB_USED + FB_FREE (+ reserved)
    "power_w",  # DCGM_FI_DEV_POWER_USAGE
    "temp_c",  # DCGM_FI_DEV_GPU_TEMP
    "sm_clock_mhz",  # DCGM_FI_DEV_SM_CLOCK
    "clock_throttled",  # 1 if CLOCK_THROTTLE_REASONS has a HW/thermal/power bit set
    "allocated",  # 1 if kubelet pod-resources says a pod holds this GPU
)

SERVICES = (
    "chat-llm",
    "embed",
    "rerank",
    "asr",
    "ocr",
    "recsys-rank",
    "finetune",
    "batch-eval",
    "image-gen",
    "research-nb",
)

# Planted facts the tasks should recover (test_tasks.py asserts them).
DEAD_GPU = ("ocr", 5)  # stops reporting 36 h before the end of the window (XID 79)
DEAD_FOR_S = 36 * 3600
HOT_GPU = ("asr", 3)  # sticky routing sends it ~1.8x the traffic of its siblings
UNALLOCATED = {("rerank", 6), ("rerank", 7)}  # free capacity, not waste
SPIKE_DAY = 10  # chat-llm traffic spike: day index, 15:00-15:40 UTC
SLO_P99_MS = 1_500


def host_of(service: str) -> str:
    return f"gpu-node-{SERVICES.index(service) + 1:02d}"


def gpu_path(service: str, gpu: int, metric: str) -> str:
    return f"gpu.prod.{service}.{host_of(service)}.gpu{gpu}.{metric}"


@dataclass(frozen=True)
class Sample:
    util: float
    sm_active: float
    fb_used_mib: float
    temp_c: float
    sm_clock_mhz: float
    clock_throttled: float
    allocated: float

    @property
    def power_w(self) -> float:
        """Roughly linear in SM activity, scaled down when clocks drop."""
        return min(TDP_W, 70 + 6.3 * self.sm_active * self.sm_clock_mhz / MAX_CLOCK_MHZ)


def _diurnal(hour: float) -> float:
    """0 at 02:00, 1 at 14:00 (UTC is treated as the users' local time)."""
    return 0.5 - 0.5 * math.cos(2 * math.pi * (hour - 2) / 24)


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def chat_llm_sm(day: float, hour: float) -> float:
    """Demand grows 0.8 %/day; a 40-minute spike on SPIKE_DAY pushes past the latency knee."""
    sm = (20 + 46.7 * _diurnal(hour)) * 1.008**day
    if int(day) == SPIKE_DAY and 15.0 <= hour < 15 + 40 / 60:
        sm *= 1.25
    return sm


def chat_llm_p99_ms(sm_avg: float) -> float:
    """Queueing knee: flat until ~70 % SM active, then quadratic. Breaches 1500 ms near 84 %."""
    return 650 + 4000 * max(0.0, (sm_avg - 70) / 30) ** 2


def asr_p99_ms(sm_hot_gpu: float) -> float:
    return 300 + 2500 * max(0.0, (sm_hot_gpu - 85) / 15) ** 2


def sample(service: str, gpu: int, ts: int, start_ts: int, rng: random.Random) -> Sample:
    """One GPU at one instant. `rng` is per-series so runs are reproducible."""
    day = (ts - start_ts) / 86_400
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    hour = dt.hour + dt.minute / 60
    weekday = dt.weekday() < 5
    d = _diurnal(hour)
    noise = rng.gauss(0, 1.5)

    util_factor, util_offset = 1.15, 2.0
    fb_frac = 0.30
    temp_extra = 0.0
    clock = MAX_CLOCK_MHZ
    throttled = 0.0
    allocated = 1.0

    if service == "chat-llm":
        sm = chat_llm_sm(day, hour) + noise
        util_factor, util_offset = 1.35, 5
        fb_frac = 0.92  # vLLM pre-allocates the KV cache: flat, says nothing about load
    elif service == "embed":
        sm = (88 if 1 <= hour < 3 else 8) + noise  # nightly re-index, idle otherwise
        util_factor = 1.1
    elif service == "rerank":
        if (service, gpu) in UNALLOCATED:
            return Sample(0, 0, 520, 31, 345, 0, 0)  # idle clocks, driver context only
        sm = 8 + 10 * d + noise
        fb_frac = 0.20
    elif service == "asr":
        base = 15 + 40 * d
        sm = (min(99, 1.7 * base + 6) if (service, gpu) == HOT_GPU else base) + noise
        fb_frac = 0.45
    elif service == "ocr":
        sm = 6 + 18 * d + noise
        fb_frac = 0.25
    elif service == "recsys-rank":
        work = 63 + 4 * d
        if 11 <= hour < 19:  # hot aisle: every GPU on this host thermally throttles
            clock = 1_410 + rng.gauss(0, 15)
            throttled = 1.0
            temp_extra = 14
            work *= MAX_CLOCK_MHZ / clock  # same work at lower clock = more busy time
        sm = work + noise
    elif service == "finetune":
        in_checkpoint = (ts // 60) % 120 < 6  # 6-minute checkpoint every 2 h
        sm = 2 + abs(noise) if in_checkpoint else 82 + noise
        util_factor, util_offset = (0, 0) if in_checkpoint else (1.4, 0)
        fb_frac = 0.97 if gpu == 0 else 0.84  # rank 0 also holds optimizer extras
    elif service == "batch-eval":
        busy = weekday and 9 <= hour < 18
        sm = 70 + noise if busy else 0.8 + abs(noise) * 0.2
        util_factor = 1.2
        fb_frac = 0.55 if busy else 0.40
    elif service == "image-gen":
        sm = 22 + 8 * d + noise  # tiny kernels, batch size 1
        return Sample(
            util=_clamp(85 + 10 * d + noise),
            sm_active=_clamp(sm),
            fb_used_mib=0.38 * FB_TOTAL_MIB,
            temp_c=36 + 0.4 * sm,
            sm_clock_mhz=MAX_CLOCK_MHZ,
            clock_throttled=0,
            allocated=1,
        )
    elif service == "research-nb":
        if gpu < 2:
            session = weekday and 10 <= hour < 18 and rng.random() < 0.6
            sm = 25 + noise if session else 0.5
        else:
            sm = abs(rng.gauss(0.3, 0.2))  # notebook loaded a model and walked away
        fb_frac = 0.30 if gpu < 2 else 0.22
    else:
        raise ValueError(service)

    sm = _clamp(sm)
    util = _clamp(sm * util_factor + util_offset) if sm > 1 else 0.0
    return Sample(
        util=util,
        sm_active=sm,
        fb_used_mib=fb_frac * FB_TOTAL_MIB + rng.gauss(0, 150),
        temp_c=34 + 0.45 * sm + temp_extra + rng.gauss(0, 0.5),
        sm_clock_mhz=clock if sm > 1 else 345,
        clock_throttled=throttled,
        allocated=allocated,
    )


def is_reporting(service: str, gpu: int, ts: int, end_ts: int) -> bool:
    return not ((service, gpu) == DEAD_GPU and ts > end_ts - DEAD_FOR_S)
