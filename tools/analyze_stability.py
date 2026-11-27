#!/usr/bin/env python3
"""Measure run-to-run stability of LLM scoring across repeated identical runs."""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from aggregate_scores import aggregate, load  # noqa: E402


def collect_rep(run_dir: Path, template: dict[str, Any], static_dir: Path | None) -> dict[str, Any]:
    files = sorted(run_dir.glob("*.json"))
    if not files:
        return {"samples": {}}
    code, payload = aggregate(files, template, None, static_dir)
    if code != 0:
        return {"samples": {}, "error": payload.get("error")}
    samples = {item["sample_id"]: item for item in payload.get("samples", [])}
    dimensions: dict[str, dict[str, list[int]]] = {}
    for path in files:
        data = load(path)
        for item in data.get("dimension_scores", []):
            dimensions.setdefault(item["id"], {}).setdefault(path.stem, []).append(item["score"])
    return {"samples": samples, "dimensions": dimensions}


def stats(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"count": 0}
    return {
        "count": len(values),
        "mean": round(statistics.fmean(values), 2),
        "min": min(values),
        "max": max(values),
        "spread": round(max(values) - min(values), 2),
        "stdev": round(statistics.pstdev(values), 2),
    }


def analyze(run_dirs: list[Path], template: dict[str, Any], static_dir: Path | None, tolerance: float) -> dict[str, Any]:
    reps = [collect_rep(run_dir, template, static_dir) for run_dir in run_dirs]
    sample_ids: list[str] = []
    for rep in reps:
        for sample_id in rep.get("samples", {}):
            if sample_id not in sample_ids:
                sample_ids.append(sample_id)
    samples: list[dict[str, Any]] = []
    for sample_id in sample_ids:
        entries = []
        for index, rep in enumerate(reps, start=1):
            item = rep.get("samples", {}).get(sample_id)
            if not item:
                continue
            entries.append(
                {
                    "rep": index,
                    "total": item["total"],
                    "minimum_dimension": item["minimum_dimension"],
                    "fact_score": item["fact_score"],
                    "verdict": item["verdict"],
                }
            )
        if not entries:
            continue
        dimension_spread = {}
        dimension_values: dict[str, list[int]] = {}
        for rep in reps:
            for dimension, per_sample in rep.get("dimensions", {}).items():
                dimension_values.setdefault(dimension, []).extend(per_sample.get(sample_id, []))
        for dimension, values in dimension_values.items():
            if values:
                dimension_spread[dimension] = max(values) - min(values)
        total_stats = stats([entry["total"] for entry in entries])
        fact_values = [entry["fact_score"] for entry in entries]
        verdicts = {entry["verdict"] for entry in entries}
        samples.append(
            {
                "sample_id": sample_id,
                "reps": entries,
                "total": total_stats,
                "fact_score": stats(fact_values),
                "dimension_spread": dimension_spread,
                "max_dimension_spread": max(dimension_spread.values()) if dimension_spread else 0,
                "verdict_stable": len(verdicts) == 1,
                "verdicts": sorted(verdicts),
                "within_tolerance": total_stats.get("spread", 0) <= tolerance,
            }
        )
    within = sum(1 for item in samples if item["within_tolerance"])
    stable = sum(1 for item in samples if item["verdict_stable"])
    return {
        "schema_version": "1.0",
        "reps": len(run_dirs),
        "tolerance": tolerance,
        "samples": samples,
        "summary": {
            "total_samples": len(samples),
            "within_tolerance": within,
            "verdict_stable": stable,
            "verdict_unstable": len(samples) - stable,
            "max_total_spread": max((item["total"].get("spread", 0) for item in samples), default=0),
            "max_dimension_spread": max((item["max_dimension_spread"] for item in samples), default=0),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", required=True, nargs="+", type=Path)
    parser.add_argument("--template", required=True, type=Path)
    parser.add_argument("--static-dir", type=Path)
    parser.add_argument("--tolerance", type=float, default=5.0)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        template = load(args.template)
        payload = analyze(args.runs, template, args.static_dir, args.tolerance)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"summary": {"verdict": "ERROR"}, "error": str(exc)}, ensure_ascii=False))
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
