#!/usr/bin/env python3
"""Probe which provider models can actually finish a scoring prompt."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import time
import urllib.parse
import http.client
import ssl

BASE = os.environ["ANTHROPIC_BASE_URL"]
TOKEN = os.environ["ANTHROPIC_AUTH_TOKEN"]
PREFIX = urllib.parse.urlparse(BASE).path.rstrip("/")
HOST = urllib.parse.urlparse(BASE).hostname


def call(model: str, prompt: str, system: str, max_tokens: int, timeout: float) -> dict:
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": 0,
        "system": system,
        "messages": [{"role": "user", "content": [{"type": "text", "text": prompt}]}],
    }
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "x-api-key": TOKEN,
        "anthropic-version": "2023-06-01",
        "Content-Length": str(len(body)),
    }
    connection = http.client.HTTPSConnection(HOST, 443, timeout=timeout, context=ssl.create_default_context())
    started = time.perf_counter()
    try:
        connection.request("POST", PREFIX + "/v1/messages", body=body, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        elapsed = round(time.perf_counter() - started, 1)
        if response.status >= 400:
            return {"model": model, "status": response.status, "elapsed": elapsed, "error": raw[:200].decode("utf-8", "replace")}
        data = json.loads(raw)
        usage = data.get("usage", {})
        blocks = [(block.get("type"), len(block.get("text") or block.get("thinking") or "")) for block in data.get("content", [])]
        text = "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")
        return {
            "model": model,
            "status": response.status,
            "elapsed": elapsed,
            "stop_reason": data.get("stop_reason"),
            "output_tokens": usage.get("output_tokens"),
            "thinking_tokens": usage.get("output_tokens_details", {}).get("thinking_tokens"),
            "blocks": blocks,
            "text_len": len(text),
            "text_head": text[:160].replace("\n", " "),
        }
    finally:
        connection.close()


def main() -> int:
    prompt_path = pathlib.Path(sys.argv[1])
    prompt = prompt_path.read_text(encoding="utf-8")
    system = sys.argv[2]
    models = sys.argv[3].split(",")
    max_tokens = int(sys.argv[4]) if len(sys.argv) > 4 else 4096
    timeout = float(sys.argv[5]) if len(sys.argv) > 5 else 300
    for model in models:
        print(json.dumps(call(model, prompt, system, max_tokens, timeout), ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
