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


def build_prompt(report: str, static: dict[str, Any], template: dict[str, Any]) -> str:
    return f'''你是 Quick Cognition concept 报告的严格评审员。只依据下方报告、静态质检结果和评分规则评分，不要补充外部事实。输出必须是合法 JSON，不要 Markdown 代码围栏。

要求：
1. 每个维度给 1-5 的整数分，并引用报告原文作为 evidence。
2. D8 事实可靠性必须抽查至少 5 条具体事实；逐条填写报告原句、引用编号、URL、来源摘录和 verified/disputed/unverifiable。
3. 报告有 [N] 不代表事实已被来源证实；无法核实就标 unverifiable，不得猜测。
4. 静态 PASS 只代表机械规则通过，不代表内容质量高。
5. 严重事实错误、静态非 PASS 或任何维度低于规则门槛，都应在 verdict 中体现。

评分规则：
{json.dumps(template, ensure_ascii=False, indent=2)}

静态质检 JSON：
{json.dumps(static, ensure_ascii=False, indent=2)}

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
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--prompt-out", required=True, type=Path)
    args = parser.parse_args(argv)
    report = args.report.read_text(encoding="utf-8")
    task = {"schema_version":"1.0","sample_id":args.report.stem,"report_path":str(args.report),"static_result":load(args.static_result),"template":load(args.template),"report":report}
    prompt = build_prompt(report, task["static_result"], task["template"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.prompt_out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")
    args.prompt_out.write_text(prompt, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
