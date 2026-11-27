import json
import tempfile
import unittest
from pathlib import Path

from fetch_sources import build_source_evidence, parse_ledger
from prepare_llm_score import build_prompt, main as prepare_main

REPORT = """<html><body>
<ul class="sources-list">
<li><strong>[1] RFC 793</strong><br>URL: <a href="https://www.rfc-editor.org/rfc/rfc793">https://www.rfc-editor.org/rfc/rfc793</a><br>访问时间：2026-07-23<br>关键事实：1981 年正式定义 TCP 协议。</li>
<li><strong>[2] Nagle, RFC 896</strong><br><a href="https://www.rfc-editor.org/rfc/rfc896">https://www.rfc-editor.org/rfc/rfc896</a><br>关键事实：1984 年提出 Nagle 算法。</li>
</ul></body></html>"""


class LedgerParsingTests(unittest.TestCase):
    def test_extracts_id_url_title_and_key_fact(self):
        sources = parse_ledger(REPORT)
        self.assertEqual(len(sources), 2)
        self.assertEqual(sources[0]["source_id"], "1")
        self.assertEqual(sources[0]["url"], "https://www.rfc-editor.org/rfc/rfc793")
        self.assertEqual(sources[0]["title"], "RFC 793")
        self.assertIn("1981", sources[0]["key_fact"])

    def test_report_without_ledger_yields_no_sources(self):
        self.assertEqual(parse_ledger("<html><body>no ledger</body></html>"), [])


class SourceEvidenceTests(unittest.TestCase):
    def test_unreachable_host_is_recorded_not_raised(self):
        html = '<ul class="sources-list"><li><strong>[1] x</strong><a href="https://source-fetch-test.invalid/a">u</a><br>关键事实：k</li></ul>'
        evidence = build_source_evidence(html, timeout=2.0)
        self.assertEqual(evidence["source_count"], 1)
        self.assertEqual(evidence["fetched_ok"], 0)
        item = evidence["sources"][0]
        self.assertEqual(item["extract_status"], "fetch_failed")
        self.assertEqual(item["excerpt"], "")
        self.assertIn("error", item)


class PreparePromptTests(unittest.TestCase):
    def test_static_error_blocks_prompt_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "r.html"
            report.write_text(REPORT, encoding="utf-8")
            static = root / "static.json"
            static.write_text(json.dumps({"summary": {"verdict": "ERROR"}}), encoding="utf-8")
            code = prepare_main([
                "--report", str(report),
                "--static-result", str(static),
                "--template", str(Path(__file__).parent / "scorecard_template.json"),
                "--out", str(root / "task.json"),
                "--prompt-out", str(root / "prompt.md"),
            ])
            self.assertEqual(code, 2)
            self.assertFalse((root / "prompt.md").exists())

    def test_prompt_includes_source_evidence(self):
        template = json.loads((Path(__file__).parent / "scorecard_template.json").read_text(encoding="utf-8"))
        evidence = {"sources": [{"source_id": "1", "url": "https://example.com/a", "key_fact": "关键事实 X", "excerpt": "原文摘录 Y", "extract_status": "ok"}]}
        prompt = build_prompt("<p>报告</p>", {"summary": {"verdict": "PASS"}}, template, evidence)
        self.assertIn("原文摘录 Y", prompt)
        self.assertIn("台账关键事实：关键事实 X", prompt)

    def test_prompt_without_evidence_marks_absence(self):
        template = json.loads((Path(__file__).parent / "scorecard_template.json").read_text(encoding="utf-8"))
        prompt = build_prompt("<p>报告</p>", {"summary": {"verdict": "PASS"}}, template, None)
        self.assertIn("无来源证据", prompt)


if __name__ == "__main__":
    unittest.main()
