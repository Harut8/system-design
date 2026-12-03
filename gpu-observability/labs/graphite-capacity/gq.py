"""Tiny Graphite render-API client: one target in, one summary row per series out.

    python gq.py 'groupByNode(gpu.prod.*.*.*.sm_active, 2, "average")' --from -7d

Stdlib only. GRAPHITE_URL defaults to the docker-compose service on localhost:8080.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.parse
import urllib.request

GRAPHITE_URL = os.environ.get("GRAPHITE_URL", "http://localhost:8080")


def render(target: str, frm: str = "-7d", until: str = "now") -> list[dict]:
    """Return Graphite's JSON: [{"target": name, "datapoints": [[value, ts], ...]}, ...]."""
    query = urllib.parse.urlencode({"target": target, "from": frm, "until": until, "format": "json"})
    with urllib.request.urlopen(f"{GRAPHITE_URL}/render?{query}", timeout=60) as resp:
        return json.load(resp)


def summarize(series: dict) -> dict:
    values = [v for v, _ in series["datapoints"] if v is not None]
    if not values:
        return {"name": series["target"], "n": 0}
    return {
        "name": series["target"],
        "n": len(values),
        "avg": sum(values) / len(values),
        "min": min(values),
        "max": max(values),
        "last": values[-1],  # last non-null: the newest bucket is often still empty
    }


def summaries(target: str, frm: str = "-7d", until: str = "now") -> dict[str, dict]:
    return {s["target"]: summarize(s) for s in render(target, frm, until)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("target")
    parser.add_argument("--from", dest="frm", default="-7d")
    parser.add_argument("--until", default="now")
    parser.add_argument("--sort", choices=["name", "avg", "max", "last"], default="name")
    args = parser.parse_args()

    rows = list(summaries(args.target, args.frm, args.until).values())
    if args.sort != "name":
        rows.sort(key=lambda r: r.get(args.sort, float("-inf")), reverse=True)
    width = min(70, max((len(r["name"]) for r in rows), default=10))
    print(f"{'series':{width}}  {'n':>6} {'avg':>10} {'min':>10} {'max':>10} {'last':>10}")
    for r in rows:
        if r["n"] == 0:
            print(f"{r['name'][:width]:{width}}  {'(no data)':>6}")
            continue
        print(
            f"{r['name'][:width]:{width}}  {r['n']:6d} {r['avg']:10.2f} {r['min']:10.2f} "
            f"{r['max']:10.2f} {r['last']:10.2f}"
        )


if __name__ == "__main__":
    main()
