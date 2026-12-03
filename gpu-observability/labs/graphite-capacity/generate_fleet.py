"""Write 14 days of synthetic fleet telemetry straight into Whisper files.

Writing Whisper directly (instead of streaming through carbon) makes a 14-day backfill
take seconds and lands every point at 1-minute precision. The lab uses a single 1m:30d
archive so the backfill skips rollup propagation. Production would add rollups, e.g.:

    [gpu_and_svc]                       [counters]
    pattern    = ^(gpu|svc)\\.           pattern           = \\.(tokens_out|requests)$
    retentions = 1m:30d,10m:400d        xFilesFactor      = 0
                                        aggregationMethod = max

Usage:  python generate_fleet.py [--out data/whisper] [--end 2026-12-03T00:00:00Z] [--seed 7]
"""

from __future__ import annotations

import argparse
import os
import random
import time
from datetime import datetime
from pathlib import Path

import whisper

import fleet

ARCHIVES = [(60, 30 * 1440)]  # 1m for 30d; see the docstring for production rollups
COUNTERS = {"tokens_out"}


def write_series(root: Path, path: str, points: list[tuple[int, float]]) -> None:
    file = root / (path.replace(".", os.sep) + ".wsp")
    file.parent.mkdir(parents=True, exist_ok=True)
    if file.exists():
        file.unlink()
    method = "max" if path.rsplit(".", 1)[-1] in COUNTERS else "average"
    whisper.create(str(file), ARCHIVES, xFilesFactor=0.0, aggregationMethod=method)
    whisper.update_many(str(file), points)


def generate(root: Path, end_ts: int, seed: int) -> int:
    start_ts = end_ts - fleet.DAYS * 86_400
    timestamps = range(start_ts, end_ts, fleet.STEP)
    written = 0

    for service in fleet.SERVICES:
        sm_by_gpu: dict[int, list[float]] = {}
        for gpu in range(8):
            rng = random.Random(f"{seed}:{service}:{gpu}")
            series: dict[str, list[tuple[int, float]]] = {m: [] for m in fleet.GPU_METRICS}
            sm_by_gpu[gpu] = []
            for ts in timestamps:
                s = fleet.sample(service, gpu, ts, start_ts, rng)
                sm_by_gpu[gpu].append(s.sm_active)
                if not fleet.is_reporting(service, gpu, ts, end_ts):
                    continue
                values = {
                    "util": s.util,
                    "sm_active": s.sm_active,
                    "fb_used_mib": s.fb_used_mib,
                    "fb_total_mib": fleet.FB_TOTAL_MIB,
                    "power_w": s.power_w,
                    "temp_c": s.temp_c,
                    "sm_clock_mhz": s.sm_clock_mhz,
                    "clock_throttled": s.clock_throttled,
                    "allocated": s.allocated,
                }
                for metric, value in values.items():
                    series[metric].append((ts, round(value, 3)))
            for metric, points in series.items():
                write_series(root, fleet.gpu_path(service, gpu, metric), points)
                written += 1

        written += _write_service_metrics(root, service, timestamps, sm_by_gpu, seed)
    return written


def _write_service_metrics(root, service, timestamps, sm_by_gpu, seed) -> int:
    rng = random.Random(f"{seed}:{service}:svc")
    if service == "chat-llm":
        tokens, p99, total = [], [], 0.0
        for i, ts in enumerate(timestamps):
            sms = [sm_by_gpu[g][i] for g in range(8)]
            efficiency = 1 + rng.gauss(0, 0.03)  # batch mix: prompt length varies minute to minute
            total += sum(sms) / 100 * fleet.TOKENS_PER_GPU_AT_FULL_SM * efficiency * fleet.STEP
            tokens.append((ts, round(total)))
            p99.append((ts, round(fleet.chat_llm_p99_ms(sum(sms) / 8) + rng.gauss(0, 25), 1)))
        write_series(root, "svc.chat-llm.tokens_out", tokens)
        write_series(root, "svc.chat-llm.latency_p99_ms", p99)
        return 2
    if service == "asr":
        hot = fleet.HOT_GPU[1]
        p99 = [
            (ts, round(fleet.asr_p99_ms(sm_by_gpu[hot][i]) + rng.gauss(0, 10), 1))
            for i, ts in enumerate(timestamps)
        ]
        write_series(root, "svc.asr.latency_p99_ms", p99)
        return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=Path(__file__).parent / "data" / "whisper")
    parser.add_argument("--end", help="ISO-8601 end of window (default: now)")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    end = int(datetime.fromisoformat(args.end).timestamp()) if args.end else int(time.time())
    end -= end % fleet.STEP
    t0 = time.time()
    n = generate(args.out, end, args.seed)
    print(f"wrote {n} series to {args.out} in {time.time() - t0:.1f}s (window ends {end})")


if __name__ == "__main__":
    main()
