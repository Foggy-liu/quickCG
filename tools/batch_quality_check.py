#!/usr/bin/env python3
"""Run concept quality checks over a manifest of generated HTML reports."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from quality_check import QualityChecker  # noqa: E402


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def check_sample(sample: dict[str, Any], root: Path, mode: str, search_count: int | None) -> dict[str, Any]:
    report_path = Path(sample["report_path"])
    if not report_path.is_absolute():
        report_path = root / report_path
    result: dict[str, Any] = {
        "id": sample["id"],
        "concept": sample.get("concept"),
        "domain": sample.get("domain"),
        "report_path": str(report_path),
    }
    if not report_path.is_file():
        result["static"] = {"summary": {"verdict": "ERROR"}, "error": "report file not found"}
        return result
    try:
        html = report_path.read_text(encoding="utf-8")
        result["static"] = QualityChecker(html, report_path, mode, search_count).run()
    except (OSError, UnicodeError, ValueError) as exc:
        result["static"] = {"summary": {"verdict": "ERROR"}, "error": str(exc)}
    transcript = sample.get("transcript_path")
    if transcript:
        transcript_path = Path(transcript)
        if not transcript_path.is_absolute():
            transcript_path = root / transcript_path
        result["transcript"] = {
            "path": str(transcript_path),
            "exists": transcript_path.is_file(),
        }
    return result


def run(manifest_path: Path, out_dir: Path) -> tuple[int, dict[str, Any]]:
    manifest = load_json(manifest_path)
    if manifest.get("mode", "concept") != "concept":
        raise ValueError("batch_quality_check only supports mode=concept")
    samples = manifest.get("samples")
    if not isinstance(samples, list):
        raise ValueError("manifest.samples must be an array")
    root_value = manifest.get("root_dir", ".")
    root = Path(root_value)
    if not root.is_absolute():
        root = (manifest_path.parent / root).resolve()
    search_count = manifest.get("search_count")
    if search_count is not None and not isinstance(search_count, int):
        raise ValueError("manifest.search_count must be an integer or null")
    reports = [check_sample(item, root, "concept", search_count) for item in samples]
    verdicts = [item["static"]["summary"]["verdict"] for item in reports]
    summary = {
        "total": len(reports),
        "passed": verdicts.count("PASS"),
        "failed": verdicts.count("FAIL"),
        "errors": verdicts.count("ERROR"),
        "verdict": "ERROR" if "ERROR" in verdicts else "FAIL" if "FAIL" in verdicts else "PASS",
    }
    payload = {
        "schema_version": "1.0",
        "batch_id": manifest.get("batch_id", manifest_path.stem),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "concept",
        "search_count": search_count,
        "summary": summary,
        "samples": reports,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "batch_report.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return (2 if summary["errors"] else 1 if summary["failed"] else 0), payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        code, payload = run(args.manifest, args.out_dir)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"summary": {"verdict": "ERROR"}, "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
