#!/usr/bin/env python3
"""Merge run_llm_score.py scoring_meta into aggregate_scores.py summary.json.

After scoring each prompt individually via ``--prompt + --out``, the batch
aggregate has no record of provider / latency / token usage.  This script
walks every ``<id>.json`` under the scores directory, accumulates the
``scoring_meta`` block, and rewrites the summary.json with a top-level
``scoring_meta_aggregate`` field so that downstream readers can audit the
LLM call.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import OrderedDict
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scores-dir", required=True, type=Path)
    parser.add_argument("--summary", required=True, type=Path)
    args = parser.parse_args(argv)

    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    samples: list[dict] = summary.get("samples", [])

    scored_samples: list[dict] = []
    metas: list[dict] = []
    total_attempts = 0
    total_latency = 0
    retries_used = 0
    succeeded = 0
    failed = 0

    for entry in samples:
        source_path = Path(entry.get("source", ""))
        sample_id = entry.get("sample_id")
        score_path = args.scores_dir / f"{sample_id}.json"
        if not score_path.is_file():
            failed += 1
            scored_samples.append(entry)
            continue
        score = json.loads(score_path.read_text(encoding="utf-8"))
        meta = score.get("scoring_meta") or {}
        if meta:
            metas.append(meta)
            total_attempts += meta.get("attempt", 0) or 0
            total_latency += meta.get("latency_ms", 0) or 0
            retries_used += max(0, (meta.get("attempt") or 1) - 1)
            succeeded += 1
        else:
            failed += 1
        scored_samples.append(entry)

    if metas:
        # All successful LLM calls share the same provider config.
        first = metas[0]
        aggregate = OrderedDict()
        aggregate["provider"] = first.get("provider")
        aggregate["model"] = first.get("model")
        aggregate["base_url"] = first.get("base_url")
        aggregate["temperature"] = first.get("temperature")
        aggregate["max_tokens"] = first.get("max_tokens")
        aggregate["samples_succeeded"] = succeeded
        aggregate["samples_failed"] = failed
        aggregate["total_attempts"] = total_attempts
        aggregate["total_latency_ms"] = total_latency
        aggregate["retries_used"] = retries_used
        # Token usage rolled up.
        agg_usage: dict[str, int] = {}
        for meta in metas:
            for k, v in (meta.get("usage") or {}).items():
                if not isinstance(v, (int, float)):
                    continue
                agg_usage[k] = agg_usage.get(k, 0) + int(v)
        if agg_usage:
            aggregate["total_usage"] = agg_usage
        summary["scoring_meta_aggregate"] = aggregate

        # Per-sample trace.
        trace: list[dict] = []
        for entry, meta in zip(samples, metas + [None] * max(0, len(samples) - len(metas))):
            if meta is None:
                trace.append({"sample_id": entry.get("sample_id"), "verdict": entry.get("verdict")})
            else:
                trace.append({
                    "sample_id": entry.get("sample_id"),
                    "verdict": entry.get("verdict"),
                    "attempt": meta.get("attempt"),
                    "latency_ms": meta.get("latency_ms"),
                    "finish_reason": meta.get("finish_reason"),
                    "raw_response_chars": meta.get("raw_response_chars"),
                    "usage": meta.get("usage"),
                })
        summary["sample_trace"] = trace

    args.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"scoring_meta_aggregate": summary.get("scoring_meta_aggregate")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
