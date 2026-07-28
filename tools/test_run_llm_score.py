import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
from run_llm_score import (  # noqa: E402
    PROVIDER_NAME,
    attach_meta,
    dry_run_score,
    load_config,
    parse_response,
)


class LoadConfigTests(unittest.TestCase):
    def setUp(self):
        self._saved = {}
        for key in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_MODEL", "ANTHROPIC_TEMPERATURE"):
            self._saved[key] = None
            if key in __import__("os").environ:
                self._saved[key] = __import__("os").environ.pop(key)

    def tearDown(self):
        for key, value in self._saved.items():
            if value is not None:
                __import__("os").environ[key] = value
            elif key in __import__("os").environ:
                del __import__("os").environ[key]

    def _args(self, **overrides):
        defaults = {
            "temperature": 0.0,
            "max_tokens": 4096,
            "max_retries": 2,
            "timeout": 60.0,
            "dry_run": False,
            "system": None,
            "settings": None,
        }
        defaults.update(overrides)
        return mock.Mock(**defaults)

    def test_env_only(self):
        import os
        os.environ["ANTHROPIC_BASE_URL"] = "https://api.minimaxi.com/anthropic"
        os.environ["ANTHROPIC_AUTH_TOKEN"] = "token"
        os.environ["ANTHROPIC_MODEL"] = "MiniMax-M3"
        cfg = load_config(self._args())
        self.assertEqual(cfg["model"], "MiniMax-M3")
        self.assertEqual(cfg["base_url"], "https://api.minimaxi.com/anthropic")
        self.assertEqual(cfg["auth_token"], "token")

    def test_missing_required_exits(self):
        with self.assertRaises(SystemExit) as ctx:
            load_config(self._args())
        self.assertIn("missing required config", str(ctx.exception))

    def test_settings_fallback(self):
        import os
        os.environ["ANTHROPIC_AUTH_TOKEN"] = "token"
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "settings.json"
            settings.write_text(json.dumps({"anthropic": {"base_url": "https://api.minimaxi.com/anthropic", "model": "MiniMax-M3"}}), encoding="utf-8")
            cfg = load_config(self._args(settings=settings))
            self.assertEqual(cfg["base_url"], "https://api.minimaxi.com/anthropic")
            self.assertEqual(cfg["model"], "MiniMax-M3")


class ParseResponseTests(unittest.TestCase):
    def test_strips_fence(self):
        body = {"schema_version": "1.0", "sample_id": "x", "dimension_scores": [{"id": "D1", "score": 3}], "fact_check_evidence": [], "major_errors": [], "verdict": "PASS"}
        resp = {"content": [{"type": "text", "text": "```json\n" + json.dumps(body) + "\n```"}]}
        self.assertEqual(parse_response(resp), body)

    def test_missing_key_raises(self):
        resp = {"content": [{"type": "text", "text": "{\"schema_version\":\"1.0\"}"}]}
        with self.assertRaises(ValueError) as ctx:
            parse_response(resp)
        self.assertIn("missing keys", str(ctx.exception))

    def test_trims_trailing_chatter(self):
        body = {"schema_version": "1.0", "sample_id": "x", "dimension_scores": [{"id": "D1", "score": 3}], "fact_check_evidence": [], "major_errors": [], "verdict": "PASS"}
        chatter = "\n\n以上总分约为 79 分，未达 pass_score 80，verdict=REVIEW。"
        resp = {"content": [{"type": "text", "text": json.dumps(body, ensure_ascii=False) + chatter}]}
        self.assertEqual(parse_response(resp), body)

    def test_extract_object_handles_nested_quotes(self):
        body = {"schema_version": "1.0", "sample_id": "x", "dimension_scores": [{"id": "D1", "score": 3, "notes": "示例如 { foo }"}], "fact_check_evidence": [], "major_errors": [], "verdict": "PASS"}
        appended = "\n\nFAIL"
        from run_llm_score import _extract_json_object
        candidate = _extract_json_object(json.dumps(body, ensure_ascii=False) + appended)
        self.assertEqual(json.loads(candidate), body)


class AttachMetaTests(unittest.TestCase):
    def test_meta_keys_present(self):
        score = {"schema_version": "1.0", "sample_id": "x"}
        resp = {"_attempt": 2, "_latency_ms": 1234, "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 20}, "content": [{"type": "text", "text": "abc"}]}
        cfg = {"base_url": "https://api.minimaxi.com/anthropic", "model": "MiniMax-M3", "temperature": 0.0}
        args = mock.Mock(max_tokens=4096)
        attach_meta(score, resp, cfg, Path("x.md"), args)
        meta = score["scoring_meta"]
        self.assertEqual(meta["provider"], PROVIDER_NAME)
        self.assertEqual(meta["model"], "MiniMax-M3")
        self.assertEqual(meta["attempt"], 2)
        self.assertEqual(meta["latency_ms"], 1234)
        self.assertEqual(meta["usage"]["input_tokens"], 10)


class DryRunTests(unittest.TestCase):
    def test_dry_run_score_has_all_dimensions(self):
        from pathlib import Path
        template = json.loads((Path(__file__).parent / "scorecard_template.json").read_text(encoding="utf-8"))
        args = mock.Mock(max_tokens=4096, template=Path(__file__).parent / "scorecard_template.json")
        cfg = {"base_url": "https://api.minimaxi.com/anthropic", "model": "MiniMax-M3", "temperature": 0.0}
        score = dry_run_score(Path("abc.md"), args, cfg)
        self.assertEqual(len(score["dimension_scores"]), len(template["dimensions"]))
        self.assertEqual(len(score["fact_check_evidence"]), 5)
        self.assertEqual(score["scoring_meta"]["finish_reason"], "dry_run")


class CliDryRunTests(unittest.TestCase):
    def test_batch_dry_run(self):
        import os
        from run_llm_score import main
        os.environ["ANTHROPIC_BASE_URL"] = "https://api.minimaxi.com/anthropic"
        os.environ["ANTHROPIC_AUTH_TOKEN"] = "token"
        os.environ["ANTHROPIC_MODEL"] = "MiniMax-M3"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prompts_dir = root / "llm_prompts"
            prompts_dir.mkdir()
            for name in ("a-v1", "b-v1"):
                (prompts_dir / f"{name}.md").write_text("# prompt stub", encoding="utf-8")
            code = main(["--batch", str(root), "--out-dir", str(root / "out"), "--dry-run"])
            self.assertEqual(code, 0)
            self.assertTrue((root / "summary.json").exists())
            self.assertTrue((root / "out" / "a-v1.json").exists())
            self.assertTrue((root / "out" / "b-v1.json").exists())
            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["scoring_meta_aggregate"]["model"], "MiniMax-M3")
            self.assertEqual(summary["scoring_meta_aggregate"]["samples_succeeded"], 2)


if __name__ == "__main__":
    unittest.main()