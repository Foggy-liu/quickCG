#!/usr/bin/env python3
"""Fetch every source listed in a report's ledger so the scorer can fact-check claims.

The LLM scorer used to see only the report HTML, so any claim it could not
recall from its own weights had to be marked ``unverifiable``. Feeding the
actual page text back into the prompt turns that guess into a real check.
"""
from __future__ import annotations

import argparse
import gzip
import html as html_lib
import http.client
import json
import re
import ssl
import urllib.parse
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

USER_AGENT = "quickCG-source-fetcher/1.0 (report fact-check evidence)"

LEDGER_RE = re.compile(r'<ul class="sources-list"[^>]*>(.*?)</ul>', re.S)
LI_RE = re.compile(r"<li[^>]*>(.*?)</li>", re.S)
HREF_RE = re.compile(r'href="(https?://[^"]+)"', re.I)
ID_RE = re.compile(r"\[(\d+)\]")
STRONG_RE = re.compile(r"<strong[^>]*>(.*?)</strong>", re.S)
KEY_FACT_RE = re.compile(r"关键事实[:：](.*)$", re.S)
TAG_RE = re.compile(r"<[^>]+>")
SCRIPT_RE = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.S | re.I)


def clean_text(fragment: str) -> str:
    text = TAG_RE.sub(" ", SCRIPT_RE.sub(" ", fragment))
    text = html_lib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_ledger(report_html: str) -> list[dict[str, Any]]:
    """Return one entry per ledger item that carries an http(s) URL."""
    block = LEDGER_RE.search(report_html)
    if not block:
        return []
    sources: list[dict[str, Any]] = []
    for item in LI_RE.findall(block.group(1)):
        urls = HREF_RE.findall(item)
        if not urls:
            continue
        identifier = ID_RE.search(item)
        strong = STRONG_RE.search(item)
        key_fact = KEY_FACT_RE.search(clean_text(item))
        title = clean_text(strong.group(1)) if strong else ""
        title = re.sub(r"^\[\d+\]\s*", "", title)
        sources.append(
            {
                "source_id": identifier.group(1) if identifier else "",
                "title": title,
                "url": urls[0],
                "key_fact": key_fact.group(1).strip() if key_fact else "",
            }
        )
    return sources


def decode_body(body: bytes, encoding: str | None) -> bytes:
    encoding = (encoding or "").lower()
    if encoding == "gzip":
        try:
            return gzip.decompress(body)
        except OSError:
            return body
    if encoding == "deflate":
        try:
            return zlib.decompress(body)
        except zlib.error:
            return zlib.decompress(body, -zlib.MAX_WBITS)
    return body


def fetch(url: str, timeout: float, max_bytes: int, max_redirects: int = 5) -> dict[str, Any]:
    """GET a URL, following redirects. Returns status/headers/body plus the final URL."""
    current = url
    for _ in range(max_redirects + 1):
        result = _fetch_once(current, timeout, max_bytes)
        if result.get("fetch_status") in {301, 302, 303, 307, 308} and result.get("location"):
            current = urllib.parse.urljoin(current, result["location"])
            continue
        result["final_url"] = current
        return result
    return {"fetch_status": 0, "error": "too many redirects", "final_url": current}


def _fetch_once(url: str, timeout: float, max_bytes: int) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return {"fetch_status": 0, "error": f"unsupported url: {url}"}
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    context = ssl.create_default_context()
    connection = None
    try:
        if parsed.scheme == "https":
            connection = http.client.HTTPSConnection(parsed.hostname, 443, timeout=timeout, context=context)
        else:
            connection = http.client.HTTPConnection(parsed.hostname, 80, timeout=timeout)
        connection.request("GET", path, headers={"User-Agent": USER_AGENT, "Accept": "*/*", "Accept-Encoding": "gzip, deflate"})
        response = connection.getresponse()
        raw = response.read(max_bytes + 1)
        truncated = len(raw) > max_bytes
        body = decode_body(raw[:max_bytes], response.getheader("Content-Encoding"))
        return {
            "fetch_status": response.status,
            "content_type": response.getheader("Content-Type") or "",
            "location": response.getheader("Location") or "",
            "truncated": truncated,
            "body": body,
        }
    except (OSError, http.client.HTTPException, zlib.error) as exc:
        return {"fetch_status": 0, "error": str(exc)}
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass


PDF_STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.S)
PDF_STRING_RE = re.compile(rb"\((?:\\.|[^\\()])*\)", re.S)
PDF_KERN_RE = re.compile(rb"(-?\d+(?:\.\d+)?)\s*(?= TJ|Tj|\])")
RFC_TXT_RE = re.compile(r"^/rfc/rfc(\d+)$", re.I)


def pdf_text_quality(text: str) -> float:
    """Share of characters that look like real text (guards against subset fonts)."""
    if not text:
        return 0.0
    printable = sum(1 for ch in text if ch.isprintable() and (ord(ch) < 128 or ch.isalpha()))
    return printable / len(text)


def extract_pdf_text(data: bytes, max_chars: int) -> str:
    """Best-effort text extraction for simple text-layer PDFs (no external deps).

    Pulls literal strings out of the content streams and restores word breaks
    from TJ kerning. Scanned PDFs and subset-encoded fonts yield garbage, which
    the caller reports as an extraction failure rather than as a real source.
    """
    parts: list[str] = []
    for match in PDF_STREAM_RE.finditer(data):
        raw = match.group(1)
        try:
            decoded = zlib.decompress(raw)
        except zlib.error:
            decoded = raw
        if b"Tj" not in decoded and b"TJ" not in decoded:
            continue
        text = decoded.decode("latin-1", errors="replace")
        for piece in re.finditer(r"\[(?P<array>[^\]]*)\]\s*TJ|\((?P<lit>(?:\\.|[^\\()])*)\)\s*(?:Tj|\])", text):
            if piece.group("lit") is not None:
                literal = re.sub(r"\\([()\\])", r"\1", piece.group("lit"))
                parts.append(literal)
                continue
            array = piece.group("array")
            previous_end = 0
            for item in re.finditer(r"\((?P<lit>(?:\\.|[^\\()])*)\)|(?P<kern>-?\d+(?:\.\d+)?)", array):
                if item.group("lit") is not None:
                    literal = re.sub(r"\\([()\\])", r"\1", item.group("lit"))
                    parts.append(literal)
                    previous_end = item.end()
                else:
                    kern = float(item.group("kern"))
                    if abs(kern) > 100 and item.start() > previous_end:
                        parts.append(" ")
        parts.append(" ")
    text = re.sub(r"[ \t]+", " ", "".join(parts))
    text = re.sub(r"\s+", " ", text).strip()[:max_chars]
    return text if pdf_text_quality(text) >= 0.9 else ""


def plain_text_candidate(url: str) -> str | None:
    """RFC Editor serves the full document as .txt — far better for fact-checking."""
    parsed = urllib.parse.urlparse(url)
    if parsed.hostname and "rfc-editor.org" in parsed.hostname:
        match = RFC_TXT_RE.match(parsed.path.rstrip("/"))
        if match:
            return f"https://www.rfc-editor.org/rfc/rfc{match.group(1)}.txt"
    return None


def build_source_evidence(
    report_html: str,
    timeout: float = 30.0,
    max_chars: int = 4000,
    max_bytes: int = 2_000_000,
) -> dict[str, Any]:
    sources = []
    for entry in parse_ledger(report_html):
        record: dict[str, Any] = dict(entry)
        record["fetched_at"] = datetime.now(timezone.utc).isoformat()
        attempts = [candidate for candidate in (plain_text_candidate(entry["url"]), entry["url"]) if candidate]
        result: dict[str, Any] = {}
        for candidate in attempts:
            result = fetch(candidate, timeout, max_bytes)
            if result.get("fetch_status", 0) == 200:
                break
        record["fetch_status"] = result.get("fetch_status", 0)
        record["content_type"] = result.get("content_type", "")
        record["final_url"] = result.get("final_url", entry["url"])
        if "error" in result or record["fetch_status"] != 200:
            record["extract_status"] = "fetch_failed"
            record["error"] = result.get("error", f"http {record['fetch_status']}")
            record["excerpt"] = ""
            sources.append(record)
            continue
        content_type = record["content_type"].lower()
        if "pdf" in content_type or record["final_url"].lower().endswith(".pdf"):
            excerpt = extract_pdf_text(result["body"], max_chars)
            record["extract_status"] = "ok" if excerpt else "binary_unavailable"
            record["excerpt"] = excerpt
            sources.append(record)
            continue
        charset_match = re.search(r"charset=([\w-]+)", content_type)
        charset = charset_match.group(1) if charset_match else "utf-8"
        try:
            text = result["body"].decode(charset, errors="replace")
        except LookupError:
            text = result["body"].decode("utf-8", errors="replace")
        excerpt = clean_text(text)[:max_chars]
        record["extract_status"] = "ok" if excerpt else "empty"
        record["excerpt"] = excerpt
        sources.append(record)
    fetched = sum(1 for item in sources if item["extract_status"] == "ok")
    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_count": len(sources),
        "fetched_ok": fetched,
        "fetched_failed": len(sources) - fetched,
        "sources": sources,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--max-chars", type=int, default=4000)
    args = parser.parse_args(argv)
    try:
        report_html = args.report.read_text(encoding="utf-8")
        payload = build_source_evidence(report_html, args.timeout, args.max_chars)
    except (OSError, UnicodeError) as exc:
        print(json.dumps({"summary": {"verdict": "ERROR"}, "error": str(exc)}, ensure_ascii=False))
        return 2
    payload["sample_id"] = args.report.stem
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in payload.items() if k != "sources"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
