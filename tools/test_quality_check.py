import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).parent))
from quality_check import QualityChecker, main  # noqa: E402


MINIMAL_PASS = """<!doctype html>
<html><body>
<div class="cover"><div class="tldr-text">RAG 的摘要。</div><div class="legend"><span class="tag tag-unknown">[? 未知]</span></div></div>
<div class="content">
  <div class="dimension dim-metaphor"><div class="dim-body">核心比喻</div></div>
  <div class="dimension dim-history"><div class="dim-body"><span class="tag tag-unknown">[? 未知]</span> 历史事实 [1]</div></div>
  <div class="diagram">离线 → 在线</div>
  <div class="scenario-card"><h5>场景一</h5></div>
  <div class="scenario-card"><h5>场景二</h5></div>
  <div class="scenario-card"><h5>场景三</h5></div>
  <p><span class="tag tag-reliable">[✓ 可靠][1]</span><span class="tag tag-inference">[△ 推断]</span></p>
</div>
<div class="disclaimer">本报告由 AI 辅助生成，仅供参考。</div>
<div class="sources"><ul class="sources-list">
  <li><strong>[1]</strong> 官方来源。<a href="https://example.com/source">https://example.com/source</a> 访问时间：2026-01-01 关键事实：来源说明</li>
  <li><strong>[2]</strong> 备用来源。<a href="https://example.com/second">https://example.com/second</a> 访问时间：2026-01-01 关键事实：来源说明</li>
  <li><strong>[3]</strong> 另一来源。<a href="https://example.com/third">https://example.com/third</a> 访问时间：2026-01-01 关键事实：来源说明</li>
</ul></div>
<div class="quality-check"><ul><li>搜索次数：5</li></ul></div>
<div class="export-area"><input class="dim-cb" type="checkbox"><button onclick="exportText()">导出</button></div>
<script>function exportText() { return true; }</script>
</body></html>"""


class QualityCheckerTests(unittest.TestCase):
    def check(self, html=MINIMAL_PASS, search_count=5):
        return QualityChecker(html, Path("fixture.html"), "concept", search_count).run()

    def result(self, report, result_id):
        return next(item for item in report["results"] if item["id"] == result_id)

    def test_minimal_report_passes(self):
        report = self.check()
        self.assertEqual(report["summary"]["verdict"], "PASS")
        self.assertEqual(report["summary"]["failed"], 0)

    def test_missing_source_reference_fails(self):
        report = self.check(MINIMAL_PASS.replace("历史事实 [1]", "历史事实 [9]"))
        result = self.result(report, "C6")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["actual"]["missing"], ["9"])

    def test_unknown_in_legend_does_not_pass_body_check(self):
        html = MINIMAL_PASS.replace('<span class="tag tag-unknown">[? 未知]</span> 历史事实 [1]', "历史事实 [1]")
        report = self.check(html)
        self.assertEqual(self.result(report, "C2")["status"], "FAIL")

    def test_self_check_leakage_fails(self):
        html = MINIMAL_PASS.replace("核心比喻", "比喻自评：完整")
        report = self.check(html)
        result = self.result(report, "C10")
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("比喻自评", result["actual"]["matches"])

    def test_search_count_is_required_and_has_threshold(self):
        self.assertEqual(self.result(self.check(search_count=None), "C1")["status"], "FAIL")
        self.assertEqual(self.result(self.check(search_count=4), "C1")["status"], "FAIL")
        self.assertEqual(self.result(self.check(search_count=5), "C1")["status"], "PASS")

    def test_tail_order_fails_when_reordered(self):
        html = MINIMAL_PASS.replace(
            '<div class="disclaimer">本报告由 AI 辅助生成，仅供参考。</div>\n<div class="sources">',
            '<div class="sources">',
        ).replace(
            '</ul></div>\n<div class="quality-check">',
            '</ul></div>\n<div class="disclaimer">本报告由 AI 辅助生成，仅供参考。</div>\n<div class="quality-check">',
        )
        report = self.check(html)
        self.assertEqual(self.result(report, "C8")["status"], "FAIL")

    def test_missing_file_returns_json_error(self):
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = main(["does-not-exist.html"])
        self.assertEqual(exit_code, 2)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["summary"]["verdict"], "ERROR")

    def test_cli_emits_json(self):
        with TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "report.html"
            report_path.write_text(MINIMAL_PASS, encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                exit_code = main([str(report_path), "--search-count", "5"])
            self.assertEqual(exit_code, 0)
            payload = json.loads(output.getvalue())
            self.assertEqual(payload["summary"]["verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()
