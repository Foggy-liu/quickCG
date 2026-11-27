#!/usr/bin/env python3
"""Show how verdict gates react to threshold changes (fact_minimum / minimum_dimension)."""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from aggregate_scores import aggregate, load  # noqa: E402

SCENARIOS = [
    {"name": "current", "fact_minimum": 3, "minimum_dimension": 3},
    {"name": "fact_min_2", "fact_minimum": 2, "minimum_dimension": 3},
    {"name": "min_dim_2", "fact_minimum": 3, "minimum_dimension": 2},
    {"name": "both_2", "fact_minimum": 2, "minimum_dimension": 2},
    {"name": "both_1", "fact_minimum": 1, "minimum_dimension": 1},
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scores-dir", required=True, type=Path)
    parser.add_argument("--template", required=True, type=Path)
    parser.add_argument("--static-dir", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        base_template = load(args.template)
        files = sorted(args.scores_dir.glob("*.json"))
        if not files:
            raise ValueError(f"no scorecards in {args.scores_dir}")
        scenarios = []
        for scenario in SCENARIOS:
            template = copy.deepcopy(base_template)
            template["global_rules"]["fact_minimum"] = scenario["fact_minimum"]
            template["global_rules"]["minimum_dimension"] = scenario["minimum_dimension"]
            code, payload = aggregate(files, template, None, args.static_dir)
            if code != 0:
                raise ValueError(payload.get("error", "aggregate failed"))
            scenarios.append(
                {
                    "name": scenario["name"],
                    "fact_minimum": scenario["fact_minimum"],
                    "minimum_dimension": scenario["minimum_dimension"],
                    "summary": payload["summary"],
                    "verdicts": {item["sample_id"]: item["verdict"] for item in payload["samples"]},
                }
            )
        payload = {
            "schema_version": "1.0",
            "scores_dir": str(args.scores_dir),
            "scenarios": scenarios,
            "summary": {
                "verdict_changes": [
                    {
                        "sample_id": sample_id,
                        "current": scenarios[0]["verdicts"][sample_id],
                        "fact_min_2": scenarios[1]["verdicts"][sample_id],
                        "both_2": scenarios[3]["verdicts"][sample_id],
                    }
                    for sample_id in scenarios[0]["verdicts"]
                    if scenarios[0]["verdicts"][sample_id] != scenarios[3]["verdicts"][sample_id]
                ]
            },
        }
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"summary": {"verdict": "ERROR"}, "error": str(exc)}, ensure_ascii=False))
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
