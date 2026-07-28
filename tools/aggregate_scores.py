#!/usr/bin/env python3
"""Validate and aggregate LLM scorecard JSON files."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def load(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def validate_score(data: dict[str, Any], template: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    expected = {item["id"] for item in template["dimensions"]}
    scores = data.get("dimension_scores")
    if not isinstance(scores, list):
        return ["dimension_scores must be an array"]
    actual = [item.get("id") for item in scores if isinstance(item, dict)]
    if set(actual) != expected or len(actual) != len(expected):
        errors.append("dimension IDs must exactly match the template")
    for item in scores:
        score = item.get("score") if isinstance(item, dict) else None
        if not isinstance(score, int) or isinstance(score, bool) or not 1 <= score <= 5:
            errors.append(f"invalid score for {item.get('id', '?')}: expected integer 1-5")
    evidence = data.get("fact_check_evidence", [])
    if not isinstance(evidence, list) or len(evidence) < 5:
        errors.append("fact_check_evidence must contain at least 5 entries")
    return errors


def aggregate(files: list[Path], template: dict[str, Any], baseline: dict[str, Any] | None, static_dir: Path | None = None) -> tuple[int, dict[str, Any]]:
    dimensions = {item["id"]: item for item in template["dimensions"]}
    samples = []
    for path in files:
        data = load(path)
        errors = validate_score(data, template)
        if errors:
            return 2, {"summary": {"verdict": "ERROR"}, "error": f"{path}: {'; '.join(errors)}"}
        scores = {item["id"]: item["score"] for item in data["dimension_scores"]}
        weighted = sum(scores[key] / 5 * dimensions[key]["weight"] for key in scores)
        minimum = min(scores.values())
        fact = scores["D8"]
        canonical_id = path.stem
        if static_dir is not None:
            injected = static_dir / f"{canonical_id}.json"
            if injected.is_file():
                try:
                    static_obj = load(injected)
                    if isinstance(static_obj, dict):
                        data["static_result"] = static_obj
                except (OSError, json.JSONDecodeError):
                    pass
        static_inner = data.get("static_result", {}) if isinstance(data.get("static_result"), dict) else {}
        static_summary = static_inner.get("summary", {}) if isinstance(static_inner.get("summary"), dict) else {}
        static_verdict = static_summary.get("verdict", static_inner.get("verdict", "PASS"))
        rules = template["global_rules"]
        verdict = "PASS"
        if static_verdict != rules["required_static_verdict"] or fact < rules["fact_minimum"] or minimum < rules["minimum_dimension"] or weighted < rules["review_score"]:
            verdict = "FAIL"
        elif weighted < rules["pass_score"] or data.get("major_errors"):
            verdict = "REVIEW"
        samples.append({"sample_id": canonical_id, "total": round(weighted, 2), "minimum_dimension": minimum, "fact_score": fact, "verdict": verdict, "source": str(path)})
    verdicts = [item["verdict"] for item in samples]
    summary = {"total": len(samples), "pass": verdicts.count("PASS"), "review": verdicts.count("REVIEW"), "fail": verdicts.count("FAIL"), "verdict": "FAIL" if "FAIL" in verdicts else "REVIEW" if "REVIEW" in verdicts else "PASS"}
    payload = {"schema_version":"1.0","generated_at":datetime.now(timezone.utc).isoformat(),"summary":summary,"samples":samples}
    if baseline:
        payload["baseline"] = {"minimum_total": baseline.get("minimum_total", 80), "max_score_drop": baseline.get("max_score_drop", 10)}
    return 0, payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scores-dir", required=True, type=Path)
    parser.add_argument("--template", required=True, type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--static-dir", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        template = load(args.template)
        baseline = load(args.baseline) if args.baseline else None
        files = sorted(args.scores_dir.glob("*.json"))
        code, payload = aggregate(files, template, baseline, args.static_dir)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return code
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"summary":{"verdict":"ERROR"},"error":str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
