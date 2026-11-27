import json
import tempfile
import unittest
from pathlib import Path

from aggregate_scores import load
from analyze_stability import analyze
from threshold_sensitivity import main as sensitivity_main

TEMPLATE_PATH = Path(__file__).parent / "scorecard_template.json"


def scorecard(sample_id: str, scores: dict[str, int]) -> dict:
    template = load(TEMPLATE_PATH)
    return {
        "schema_version": "1.0",
        "sample_id": sample_id,
        "static_result": {"summary": {"verdict": "PASS"}},
        "dimension_scores": [
            {"id": item["id"], "score": scores.get(item["id"], 5), "evidence": ["x"], "notes": ""}
            for item in template["dimensions"]
        ],
        "fact_check_evidence": [
            {"claim_quote": "c", "claim_location": ".c", "source_id": "[1]", "source_url": "https://example.com", "evidence_quote": "e", "verification_status": "verified"}
            for _ in range(5)
        ],
        "major_errors": [],
        "verdict": "PASS",
    }


def write_rep(root: Path, name: str, samples: dict[str, dict]) -> Path:
    directory = root / name
    directory.mkdir(parents=True, exist_ok=True)
    for sample_id, scores in samples.items():
        (directory / f"{sample_id}.json").write_text(json.dumps(scorecard(sample_id, scores), ensure_ascii=False), encoding="utf-8")
    return directory


class StabilityAnalysisTests(unittest.TestCase):
    def test_identical_reps_have_zero_spread(self):
        template = load(TEMPLATE_PATH)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            samples = {"a-v1": {"D1": 5, "D8": 5}, "b-v1": {"D1": 2, "D8": 2}}
            runs = [write_rep(root, f"rep{i}", samples) for i in range(3)]
            payload = analyze(runs, template, None, 5.0)
            self.assertEqual(payload["summary"]["total_samples"], 2)
            self.assertEqual(payload["summary"]["within_tolerance"], 2)
            self.assertEqual(payload["summary"]["verdict_stable"], 2)
            self.assertEqual(payload["summary"]["max_total_spread"], 0.0)

    def test_jitter_beyond_tolerance_is_flagged(self):
        template = load(TEMPLATE_PATH)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run1 = write_rep(root, "rep1", {"a-v1": {"D1": 5, "D8": 5}})
            run2 = write_rep(root, "rep2", {"a-v1": {"D1": 3, "D8": 3}})
            payload = analyze([run1, run2], template, None, 5.0)
            sample = payload["samples"][0]
            self.assertEqual(sample["total"]["spread"], 12.8)
            self.assertFalse(sample["within_tolerance"])

    def test_verdict_instability_is_detected(self):
        template = load(TEMPLATE_PATH)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run1 = write_rep(root, "rep1", {"a-v1": {"D1": 5, "D8": 5}})
            run2 = write_rep(root, "rep2", {"a-v1": {"D1": 1, "D8": 1}})
            payload = analyze([run1, run2], template, None, 5.0)
            self.assertFalse(payload["samples"][0]["verdict_stable"])
            self.assertEqual(payload["summary"]["verdict_unstable"], 1)


class ThresholdSensitivityTests(unittest.TestCase):
    def test_lowering_fact_min_alone_cannot_rescue_a_failing_dimension(self):
        template = load(TEMPLATE_PATH)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scores = write_rep(root, "scores", {"a-v1": {"D8": 2}})
            out = root / "sensitivity.json"
            code = sensitivity_main([
                "--scores-dir", str(scores),
                "--template", str(TEMPLATE_PATH),
                "--out", str(out),
            ])
            self.assertEqual(code, 0)
            payload = json.loads(out.read_text(encoding="utf-8"))
            scenarios = {item["name"]: item for item in payload["scenarios"]}
            self.assertEqual(scenarios["current"]["verdicts"]["a-v1"], "FAIL")
            self.assertEqual(scenarios["fact_min_2"]["verdicts"]["a-v1"], "FAIL")
            self.assertEqual(scenarios["both_2"]["verdicts"]["a-v1"], "PASS")


if __name__ == "__main__":
    unittest.main()
