"""Unit tests for the fleet model: the planted problems exist before Graphite is involved."""

import random

import pytest

import fleet

START = 1_795_000_000 - 1_795_000_000 % 86_400  # a midnight UTC
END = START + fleet.DAYS * 86_400


def at(day: int, hour: float) -> int:
    return START + day * 86_400 + int(hour * 3600)


def sm(service: str, gpu: int, ts: int) -> float:
    return fleet.sample(service, gpu, ts, START, random.Random(0)).sm_active


def test_paths_follow_the_documented_positions():
    path = fleet.gpu_path("asr", 3, "sm_active")
    assert path == "gpu.prod.asr.gpu-node-04.gpu3.sm_active"
    assert path.split(".")[2] == "asr" and path.split(".")[4] == "gpu3"


def test_image_gen_util_lies_about_sm_activity():
    s = fleet.sample("image-gen", 0, at(3, 14), START, random.Random(0))
    assert s.util / s.sm_active > 3


def test_hot_asr_gpu_runs_far_above_its_siblings():
    ts = at(3, 14)
    assert sm("asr", fleet.HOT_GPU[1], ts) > 1.5 * sm("asr", 0, ts)


def test_dead_gpu_stops_reporting_36h_before_end():
    svc, gpu = fleet.DEAD_GPU
    assert fleet.is_reporting(svc, gpu, END - fleet.DEAD_FOR_S - 60, END)
    assert not fleet.is_reporting(svc, gpu, END - 3600, END)
    assert fleet.is_reporting("ocr", 0, END - 3600, END)


def test_unallocated_gpus_report_zero_allocation():
    s = fleet.sample("rerank", 6, at(3, 14), START, random.Random(0))
    assert s.allocated == 0 and s.sm_active == 0


def test_recsys_host_throttles_in_the_afternoon_and_sm_active_rises():
    afternoon = fleet.sample("recsys-rank", 0, at(3, 15), START, random.Random(0))
    morning = fleet.sample("recsys-rank", 0, at(3, 9), START, random.Random(0))
    assert afternoon.clock_throttled == 1 and morning.clock_throttled == 0
    assert afternoon.sm_clock_mhz < 1500
    assert afternoon.sm_active > morning.sm_active  # throttling looks like "more utilization"


def test_chat_llm_latency_knee():
    assert fleet.chat_llm_p99_ms(60) == pytest.approx(650)
    assert fleet.chat_llm_p99_ms(83) < fleet.SLO_P99_MS < fleet.chat_llm_p99_ms(85)


def test_chat_llm_grows_and_spikes_on_spike_day():
    assert fleet.chat_llm_sm(13, 14) > 1.08 * fleet.chat_llm_sm(0, 14)
    assert fleet.chat_llm_sm(fleet.SPIKE_DAY, 15.2) > 1.2 * fleet.chat_llm_sm(fleet.SPIKE_DAY, 14.9)


def test_finetune_rank0_memory_is_the_outlier():
    r0 = fleet.sample("finetune", 0, at(3, 12), START, random.Random(0)).fb_used_mib
    r1 = fleet.sample("finetune", 1, at(3, 12), START, random.Random(0)).fb_used_mib
    assert r0 / fleet.FB_TOTAL_MIB > 0.95
    assert r1 / fleet.FB_TOTAL_MIB < 0.90
