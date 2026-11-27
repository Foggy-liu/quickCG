#!/usr/bin/env python3
"""Prepare a reproducible, provider-neutral LLM scoring task."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def load(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def render_source_evidence(evidence: dict[str, Any] | None) -> str:
    if not evidence:
        return "（无来源证据——所有事实判定只能依赖报告原文与台账关键事实）"
    lines = []
    for item in evidence.get("sources", []):
        excerpt = (item.get("excerpt") or "").strip()
        if not excerpt:
            excerpt = f"<不可用：{item.get('extract_status') or 'missing'}>"
        lines.append(f"[{item.get('source_id') or '?'}] {item.get('url')}")
        if item.get("key_fact"):
            lines.append(f"    台账关键事实：{item['key_fact']}")
        lines.append(f"    原文摘录：{excerpt}")
    return "\n".join(lines) if lines else "（来源证据为空）"


def build_prompt(report: str, static: dict[str, Any], template: dict[str, Any], source_evidence: dict[str, Any] | None = None) -> str:
    return f'''你是 Quick Cognition concept 报告的严格评审员。只依据下方报告、静态质检结果、来源证据和评分规则评分，不要补充外部事实。输出必须是合法 JSON，不要 Markdown 代码围栏。

要求：
1. 每个维度给 1-5 的整数分，并引用报告原文作为 evidence。
2. D8 事实可靠性必须抽查至少 5 条具体事实；逐条填写报告原句、引用编号、URL、来源摘录和 verified/disputed/unverifiable。
3. 事实判定优先级：先用「来源证据」里的原文摘录核对——摘录支持该说法则 verified；摘录与该说法明确矛盾则 disputed；摘录与台账关键事实都不足以支撑该说法才标 unverifiable。
4. 不得因为「无法联网浏览」而把事实一律标成 unverifiable——来源证据已提供原文摘录，摘录缺失才允许 unverifiable。
5. 静态质检 verdict 只代表机械规则是否通过，不代表内容质量高；若静态 verdict 为 FAIL 或 ERROR，必须在 major_errors 中如实记录，不要自行推断其他失败原因。
6. 严重事实错误、静态非 PASS 或任何维度低于规则门槛，都应在 verdict 中体现。

评分规则：
{json.dumps(template, ensure_ascii=False, indent=2)}

静态质检 JSON：
{json.dumps(static, ensure_ascii=False, indent=2)}

来源证据（原文摘录由 tools/fetch_sources.py 抓取）：
{render_source_evidence(source_evidence)}

报告 HTML：
{report}

输出 schema：
{{"schema_version":"1.0","sample_id":"...","static_result":{{}},"dimension_scores":[{{"id":"D1","score":1,"evidence":["原文"],"notes":""}}],"fact_check_evidence":[{{"claim_quote":"","source_id":"[1]","source_url":"","evidence_quote":"","verification_status":"verified"}}],"major_errors":[],"verdict":"PASS"}}
'''


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--static-result", required=True, type=Path)
    parser.add_argument("--template", required=True, type=Path)
    parser.add_argument("--source-evidence", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--prompt-out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        report = args.report.read_text(encoding="utf-8")
        static = load(args.static_result)
        template = load(args.template)
        source_evidence = load(args.source_evidence) if args.source_evidence else None
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(json.dumps({"summary": {"verdict": "ERROR"}, "error": str(exc)}, ensure_ascii=False))
        return 2
    static_summary = static.get("summary") if isinstance(static, dict) else None
    static_verdict = static_summary.get("verdict") if isinstance(static_summary, dict) else None
    if static_verdict == "ERROR":
        print(json.dumps({"summary": {"verdict": "ERROR"}, "error": "static result is ERROR - refusing to build a scoring prompt from a failed static check"}, ensure_ascii=False))
        return 2
    task = {"schema_version":"1.0","sample_id":args.report.stem,"report_path":str(args.report),"static_result":static,"template":template,"source_evidence":source_evidence,"report":report}
    prompt = build_prompt(report, static, template, source_evidence)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.prompt_out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")
    args.prompt_out.write_text(prompt, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
