#!/usr/bin/env python3
"""Call Minimax-M3 (Anthropic-compatible /v1/messages) to score concept reports."""
from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
import http.client
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from aggregate_scores import aggregate, load, validate_score  # noqa: E402

PROVIDER_NAME = "anthropic-messages-via-https.client"
REQUIRED_KEYS = {"schema_version", "sample_id", "dimension_scores", "fact_check_evidence"}
DEFAULT_SYSTEM = (
    "你是 Quick Cognition concept 报告的严格评审员。"
    "严格按指定 JSON schema 输出，不要 Markdown 围栏，不要任何解释文字。"
)


def load_config(args: argparse.Namespace) -> dict[str, Any]:
    cfg = {
        "base_url": os.environ.get("ANTHROPIC_BASE_URL"),
        "auth_token": os.environ.get("ANTHROPIC_AUTH_TOKEN"),
        "model": os.environ.get("ANTHROPIC_MODEL", "MiniMax-M3"),
        "temperature": float(os.environ.get("ANTHROPIC_TEMPERATURE", str(args.temperature))),
    }
    settings_path = Path(args.settings) if args.settings else Path("settings.json")
    if settings_path.is_file():
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
        anthropic = data.get("anthropic", {})
        for key in ("base_url", "auth_token", "model"):
            env_value = os.environ.get(f"ANTHROPIC_{key.upper()}")
            if not env_value and anthropic.get(key):
                cfg[key] = anthropic[key]
    missing = [k for k in ("base_url", "auth_token", "model") if not cfg.get(k)]
    if missing:
        raise SystemExit(f"missing required config: {missing}")
    return cfg


def _extract_json_object(text: str) -> str:
    """Trim leading prose and trailing chatter so ``json.loads`` accepts the body.

    The model sometimes prepends a code-fence ("```json") and almost always
    appends one or two sentences of Chinese commentary after the closing brace.
    Both break strict JSON parsing with "Extra data" / "Expecting value".
    """
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
    start = text.find("{")
    if start < 0:
        return text
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return text[start:]


def parse_response(resp: dict[str, Any]) -> dict[str, Any]:
    parts = resp.get("content", [])
    text = "".join(p.get("text", "") for p in parts if p.get("type") == "text")
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
    candidate = _extract_json_object(text)
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ValueError(f"response JSON decode failed: {exc}; head={text[:200]!r}")
    missing = REQUIRED_KEYS - set(data)
    if missing:
        raise ValueError(f"scorecard missing keys: {sorted(missing)}")
    return data


def call_messages(
    cfg: dict[str, Any],
    prompt_text: str,
    system_text: str,
    timeout: float,
    max_retries: int,
    max_tokens: int,
) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(cfg["base_url"])
    host = parsed.hostname
    if not host:
        raise ValueError(f"invalid base_url: {cfg['base_url']}")
    path_prefix = parsed.path.rstrip("/")
    path = f"{path_prefix}/v1/messages"
    payload = {
        "model": cfg["model"],
        "max_tokens": max_tokens,
        "temperature": cfg["temperature"],
        "system": system_text,
        "messages": [{"role": "user", "content": [{"type": "text", "text": prompt_text}]}],
    }
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "x-api-key": cfg["auth_token"],
        "anthropic-version": "2023-06-01",
        "Content-Length": str(len(body)),
    }
    ctx = ssl.create_default_context()
    attempts = 1 + max(0, max_retries)
    last_err: Exception | None = None
    for attempt in range(1, attempts + 1):
        conn = None
        try:
            conn = http.client.HTTPSConnection(host, 443, timeout=timeout, context=ctx)
            t0 = time.perf_counter()
            conn.request("POST", path, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            latency_ms = int((time.perf_counter() - t0) * 1000)
            if resp.status >= 500:
                raise RuntimeError(f"server {resp.status}: {data[:200]!r}")
            if resp.status >= 400:
                raise RuntimeError(f"client {resp.status}: {data[:200]!r}")
            parsed_resp = json.loads(data)
            parsed_resp["_attempt"] = attempt
            parsed_resp["_latency_ms"] = latency_ms
            return parsed_resp
        except (OSError, json.JSONDecodeError, RuntimeError) as exc:
            last_err = exc
            if isinstance(exc, RuntimeError) and "client " in str(exc):
                break
            time.sleep(min(2 ** attempt, 8))
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    raise RuntimeError(f"exhausted retries: {last_err}")


def dry_run_score(prompt_path: Path, args: argparse.Namespace, cfg: dict[str, Any]) -> dict[str, Any]:
    template = load(args.template)
    dims = template["dimensions"]
    return {
        "schema_version": "1.0",
        "sample_id": prompt_path.stem,
        "static_result": {"summary": {"verdict": "PASS"}},
        "dimension_scores": [
            {"id": d["id"], "score": 3, "evidence": [f"dry-run for {prompt_path.stem}"], "notes": "dry-run"}
            for d in dims
        ],
        "fact_check_evidence": [
            {
                "claim_quote": f"dry-run claim {i}",
                "claim_location": ".dry-run",
                "source_id": "[dry]",
                "source_url": "https://example.com/dry",
                "evidence_quote": "dry-run",
                "verification_status": "unverifiable",
            }
            for i in range(5)
        ],
        "major_errors": [],
        "verdict": "PASS",
        "scoring_meta": {
            "provider": PROVIDER_NAME,
            "model": cfg["model"],
            "base_url": cfg["base_url"],
            "temperature": cfg["temperature"],
            "max_tokens": args.max_tokens,
            "attempt": 1,
            "latency_ms": 0,
            "prompt_path": str(prompt_path),
            "raw_response_chars": 0,
            "finish_reason": "dry_run",
            "usage": {},
        },
    }


def attach_meta(score: dict[str, Any], resp: dict[str, Any], cfg: dict[str, Any], prompt_path: Path, args: argparse.Namespace) -> dict[str, Any]:
    score["scoring_meta"] = {
        "provider": PROVIDER_NAME,
        "model": cfg["model"],
        "base_url": cfg["base_url"],
        "temperature": cfg["temperature"],
        "max_tokens": args.max_tokens,
        "attempt": resp["_attempt"],
        "latency_ms": resp["_latency_ms"],
        "prompt_path": str(prompt_path),
        "raw_response_chars": sum(len(p.get("text", "")) for p in resp.get("content", [])),
        "finish_reason": resp.get("stop_reason"),
        "usage": resp.get("usage", {}),
    }
    return score


def run_once(prompt_path: Path, out_path: Path, cfg: dict[str, Any], args: argparse.Namespace, template: dict[str, Any]) -> dict[str, Any]:
    if args.dry_run:
        score = dry_run_score(prompt_path, args, cfg)
    else:
        prompt_text = prompt_path.read_text(encoding="utf-8")
        system_text = args.system or DEFAULT_SYSTEM
        resp = call_messages(cfg, prompt_text, system_text, args.timeout, args.max_retries, args.max_tokens)
        data = parse_response(resp)
        data["scoring_meta"] = None
        score = attach_meta(data, resp, cfg, prompt_path, args)
    errors = validate_score(score, template)
    if errors:
        out_path.write_text(json.dumps({"summary": {"verdict": "ERROR"}, "error": "; ".join(errors), "sample_id": score.get("sample_id")}, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"sample_id": score.get("sample_id"), "verdict": "ERROR", "error": "; ".join(errors), "source": str(out_path)}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(score, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"sample_id": score.get("sample_id"), "verdict": "OK", "scoring_meta": score.get("scoring_meta"), "source": str(out_path)}


def run_batch(args: argparse.Namespace) -> int:
    cfg = load_config(args)
    template = load(args.template)
    root = Path(args.batch)
    if root.is_file() or root.suffix:
        prompts = [root]
        root_dir = root.parent
    else:
        prompts_dir = root / "llm_prompts" if (root / "llm_prompts").is_dir() else root
        prompts = sorted(prompts_dir.glob(args.prompts_glob))
        root_dir = prompts_dir
    if not prompts:
        print(json.dumps({"summary": {"verdict": "ERROR"}, "error": "no prompts found"}, ensure_ascii=False))
        return 2
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    samples: list[dict[str, Any]] = []
    agg = {"total_attempts": 0, "total_latency_ms": 0, "samples_succeeded": 0, "samples_failed": 0, "retries_used": 0}
    for prompt_path in prompts:
        out_path = out_dir / f"{prompt_path.stem}.json"
        try:
            entry = run_once(prompt_path, out_path, cfg, args, template)
        except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
            entry = {"sample_id": prompt_path.stem, "verdict": "ERROR", "error": str(exc), "source": str(out_path)}
        samples.append(entry)
        meta = entry.get("scoring_meta")
        if meta:
            agg["total_attempts"] += meta.get("attempt", 0)
            agg["total_latency_ms"] += meta.get("latency_ms", 0)
            agg["retries_used"] += max(0, meta.get("attempt", 1) - 1)
            agg["samples_succeeded"] += 1
        else:
            agg["samples_failed"] += 1
    files = sorted(out_dir.glob("*.json"))
    valid_files = [p for p in files if p.stem in {s["sample_id"] for s in samples if s.get("verdict") == "OK"}]
    if not valid_files:
        payload = {"schema_version": "1.0", "generated_at": datetime.now(timezone.utc).isoformat(), "summary": {"total": 0, "pass": 0, "review": 0, "fail": 0, "verdict": "ERROR"}, "samples": samples, "scoring_meta_aggregate": {"provider": PROVIDER_NAME, **cfg, **agg}}
        (root_dir / "summary.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 2
    code, payload = aggregate(valid_files, template, None)
    payload["samples"] = []
    for s in samples:
        meta = s.get("scoring_meta")
        if meta:
            payload["samples"].append({"sample_id": s["sample_id"], "verdict": "OK", "source": s["source"], "scoring_meta": meta})
        else:
            payload["samples"].append({"sample_id": s["sample_id"], "verdict": s.get("verdict", "ERROR"), "error": s.get("error"), "source": s.get("source")})
    payload["scoring_meta_aggregate"] = {"provider": PROVIDER_NAME, "model": cfg["model"], "base_url": cfg["base_url"], "temperature": cfg["temperature"], "max_tokens": args.max_tokens, **agg}
    summary_path = root_dir.parent / "summary.json" if root_dir.name == "llm_prompts" else root_dir / "summary.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


def run_single(args: argparse.Namespace) -> int:
    cfg = load_config(args)
    template = load(args.template)
    prompt_path = Path(args.prompt)
    out_path = Path(args.out)
    try:
        entry = run_once(prompt_path, out_path, cfg, args, template)
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        print(json.dumps({"summary": {"verdict": "ERROR"}, "error": str(exc)}, ensure_ascii=False))
        return 2
    code = 0 if entry.get("verdict") == "OK" else 2
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prompt", type=Path)
    mode.add_argument("--batch", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--prompts-glob", default="*.md")
    parser.add_argument("--template", type=Path, default=Path(__file__).parent / "scorecard_template.json")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--max-tokens", type=int, default=4096)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--system", type=str)
    args = parser.parse_args(argv)
    try:
        if args.prompt:
            if not args.out:
                parser.error("--out is required with --prompt")
            return run_single(args)
        if not args.out_dir:
            parser.error("--out-dir is required with --batch")
        return run_batch(args)
    except SystemExit as exc:
        if isinstance(exc.code, int):
            return exc.code
        raise


if __name__ == "__main__":
    raise SystemExit(main())