import json
import tempfile
import unittest
from pathlib import Path

from test_quality_check import MINIMAL_PASS
from batch_quality_check import run
from aggregate_scores import aggregate, validate_score


class BatchQualityCheckTests(unittest.TestCase):
    def test_batch_pass_and_missing_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "report.html"
            report.write_text(MINIMAL_PASS, encoding="utf-8")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"batch_id":"x","mode":"concept","search_count":5,"samples":[{"id":"ok","report_path":"report.html"},{"id":"missing","report_path":"missing.html"}]}), encoding="utf-8")
            code, payload = run(manifest, root / "out")
            self.assertEqual(code, 2)
            self.assertEqual(payload["summary"], {"total":2,"passed":1,"failed":0,"errors":1,"verdict":"ERROR"})

    def test_batch_fail_propagates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "report.html"
            report.write_text(MINIMAL_PASS.replace("历史事实 [1]", "历史事实 [9]"), encoding="utf-8")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"mode":"concept","search_count":5,"samples":[{"id":"bad","report_path":"report.html"}]}), encoding="utf-8")
            code, payload = run(manifest, root / "out")
            self.assertEqual(code, 1)
            self.assertEqual(payload["summary"]["verdict"], "FAIL")


class ScorecardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = json.loads((Path(__file__).parent / "scorecard_template.json").read_text(encoding="utf-8"))

    def score(self, value=5):
        return {"sample_id":"x","static_result":{"summary":{"verdict":"PASS"}},"dimension_scores":[{"id":item["id"],"score":value,"evidence":["quote"]} for item in self.template["dimensions"]],"fact_check_evidence":[{"claim_quote":"x","source_id":"[1]","source_url":"https://example.com","evidence_quote":"x","verification_status":"verified"} for _ in range(5)],"major_errors":[]}

    def test_valid_score_aggregates(self):
        data = self.score()
        self.assertEqual(validate_score(data, self.template), [])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            code, payload = aggregate([path], self.template, None)
            self.assertEqual(code, 0)
            self.assertEqual(payload["summary"]["verdict"], "PASS")
            self.assertEqual(payload["samples"][0]["total"], 100.0)

    def test_invalid_score_rejected(self):
        data = self.score()
        data["dimension_scores"][0]["score"] = 6
        self.assertTrue(validate_score(data, self.template))

    def test_static_failure_cannot_pass(self):
        data = self.score()
        data["static_result"]["summary"]["verdict"] = "FAIL"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            _, payload = aggregate([path], self.template, None)
            self.assertEqual(payload["summary"]["verdict"], "FAIL")


if __name__ == "__main__":
    unittest.main()
