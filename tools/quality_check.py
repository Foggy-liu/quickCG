#!/usr/bin/env python3
"""Run deterministic quality checks against a generated Quick Cognition HTML report."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable, Optional


AI_FLAVOR_PATTERNS = (
    "本质上",
    "说白了",
    "这意味着",
    "值得注意的是",
    "综上所述",
    "赋能",
    "抓手",
    "打造闭环",
    "助力",
    "激发",
    "促进",
    "推动",
    "保障",
    "非常",
    "极其",
    "相当",
    "想象空间巨大",
)

SELF_CHECK_PATTERNS = (
    "比喻自评",
    "反雷同自检",
    "自检结果",
    "内部分析",
    "为什么这个比喻深刻",
    "对作者而言",
)

VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


@dataclass
class Node:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    parent: Optional["Node"] = None
    children: list["Node"] = field(default_factory=list)
    order: int = 0
    line: int = 0

    def add(self, child: "Node") -> None:
        child.parent = self
        self.children.append(child)

    @property
    def classes(self) -> set[str]:
        return set(self.attrs.get("class", "").split())

    def has_class(self, class_name: str) -> bool:
        return class_name in self.classes

    def text(self, excluded_classes: Optional[set[str]] = None) -> str:
        excluded_classes = excluded_classes or set()
        if self.classes & excluded_classes:
            return ""
        parts: list[str] = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            else:
                parts.append(child.text(excluded_classes))
        return "".join(parts)

    def descendants(self, tag: Optional[str] = None) -> Iterable["Node"]:
        for child in self.children:
            if isinstance(child, str):
                continue
            if tag is None or child.tag == tag:
                yield child
            yield from child.descendants(tag)

    def find_all(self, tag: Optional[str] = None, class_name: Optional[str] = None) -> list["Node"]:
        result = []
        for node in self.descendants(tag):
            if class_name is None or node.has_class(class_name):
                result.append(node)
        return result

    def first(self, tag: Optional[str] = None, class_name: Optional[str] = None) -> Optional["Node"]:
        nodes = self.find_all(tag, class_name)
        return nodes[0] if nodes else None

    def path(self) -> str:
        parts: list[str] = []
        node: Optional[Node] = self
        while node is not None and node.tag != "#document":
            class_part = "".join(f".{name}" for name in sorted(node.classes))
            parts.append(f"{node.tag}{class_part}")
            node = node.parent
        return " > ".join(reversed(parts))


class TreeParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#document")
        self.stack = [self.root]
        self._order = 0

    def _attrs(self, attrs: list[tuple[str, Optional[str]]]) -> dict[str, str]:
        return {key: value or "" for key, value in attrs}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        self._order += 1
        node = Node(tag.lower(), self._attrs(attrs), order=self._order, line=self.getpos()[0])
        self.stack[-1].add(node)
        if tag.lower() not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        self._order += 1
        node = Node(tag.lower(), self._attrs(attrs), order=self._order, line=self.getpos()[0])
        self.stack[-1].add(node)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        if data:
            self.stack[-1].children.append(data)


class QualityChecker:
    def __init__(self, html: str, report_path: Path, mode: str, search_count: Optional[int]) -> None:
        parser = TreeParser()
        parser.feed(html)
        parser.close()
        self.root = parser.root
        self.html = html
        self.report_path = report_path
        self.mode = mode
        self.search_count = search_count
        self.results: list[dict] = []

    def add_result(
        self,
        result_id: str,
        rule_source: str,
        name: str,
        status: str,
        expected: str,
        actual: object,
        locations: list[str],
        message: str,
    ) -> None:
        self.results.append(
            {
                "id": result_id,
                "rule_source": rule_source,
                "name": name,
                "status": status,
                "expected": expected,
                "actual": actual,
                "locations": locations,
                "message": message,
            }
        )

    def content(self) -> Optional[Node]:
        return self.root.first(class_name="content")

    def source_items(self) -> list[Node]:
        source_list = self.root.first(class_name="sources-list")
        return source_list.find_all("li") if source_list else []

    def source_ids(self) -> set[str]:
        ids: set[str] = set()
        for item in self.source_items():
            match = re.match(r"\s*\[(\d+)\]", item.text())
            if match:
                ids.add(match.group(1))
        return ids

    def content_text(self) -> str:
        content = self.content()
        return content.text() if content else ""

    def run(self) -> dict:
        self.check_search_count()
        self.check_unknown_tag()
        self.check_ai_flavor()
        self.check_source_urls()
        self.check_quality_node()
        self.check_source_reference_integrity()
        self.check_source_fields()
        self.check_tail_order()
        self.check_concept_structure()
        self.check_self_check_leakage()
        self.check_label_form()
        self.check_quality_self_report()
        return self.output()

    def check_search_count(self) -> None:
        passed = self.search_count is not None and self.search_count >= 5
        actual = self.search_count if self.search_count is not None else "not-provided"
        self.add_result(
            "C1",
            "SKILL.md:133-143",
            "联网搜索次数",
            "PASS" if passed else "FAIL",
            ">= 5，且必须由调用方显式传入",
            actual,
            [],
            "联网搜索次数达标。" if passed else "必须通过 --search-count 传入实际搜索次数，且不少于 5 次。",
        )

    def check_unknown_tag(self) -> None:
        content = self.content()
        nodes = content.find_all(class_name="tag-unknown") if content else []
        locations = [node.path() for node in nodes]
        passed = bool(content) and bool(nodes)
        self.add_result(
            "C2",
            "SKILL.md:137-141",
            "正文中的未知标签",
            "PASS" if passed else "FAIL",
            "正文 .content 内至少有 1 个 .tag-unknown",
            len(nodes),
            locations,
            "正文存在有效未知标签。" if passed else "正文未发现有效 [? 未知] 标签；图例、质检文字中的标签不计入。",
        )

    def check_ai_flavor(self) -> None:
        text = self.content_text()
        matches: list[str] = []
        for pattern in AI_FLAVOR_PATTERNS:
            matches.extend([pattern] * text.count(pattern))
        first = self.content()
        locations = [first.path()] if matches and first else []
        passed = len(matches) <= 3
        self.add_result(
            "C3",
            "modes/concept.md:510-520",
            "AI 味词命中数",
            "PASS" if passed else "FAIL",
            "<= 3",
            {"count": len(matches), "matches": matches},
            locations,
            "AI 味词命中数在阈值内。" if passed else "AI 味词命中数超过 3，需要改写正文。",
        )

    def check_source_urls(self) -> None:
        items = self.source_items()
        urls = [
            node.attrs.get("href", "")
            for item in items
            for node in item.find_all("a")
            if node.attrs.get("href", "").startswith(("http://", "https://"))
        ]
        passed = len(urls) >= 3
        self.add_result(
            "C4",
            "SKILL.md:140",
            "来源台账 URL 数量",
            "PASS" if passed else "FAIL",
            ">= 3 个 HTTP/HTTPS URL",
            {"count": len(urls), "urls": urls},
            [],
            "来源 URL 数量达标。" if passed else "来源台账中的可追溯 URL 少于 3 个。",
        )

    def check_quality_node(self) -> None:
        node = self.root.first(class_name="quality-check")
        passed = node is not None
        self.add_result(
            "C5",
            "SKILL.md:141",
            "质检节点",
            "PASS" if passed else "FAIL",
            "存在 .quality-check",
            bool(node),
            [node.path()] if node else [],
            "发现质检节点。" if passed else "报告缺少 .quality-check 节点。",
        )

    def check_source_reference_integrity(self) -> None:
        content = self.content()
        refs = set(re.findall(r"\[(\d+)\]", content.text() if content else ""))
        ledger = self.source_ids()
        missing = sorted(refs - ledger, key=int)
        orphan = sorted(ledger - refs, key=int)
        passed = content is not None and not missing
        self.add_result(
            "C6",
            "SKILL.md:147-161",
            "正文引用与来源台账一致",
            "PASS" if passed else "FAIL",
            "正文引用编号必须存在于来源台账",
            {"body_refs": sorted(refs, key=int), "ledger_ids": sorted(ledger, key=int), "missing": missing, "orphan": orphan},
            [],
            "正文引用编号均能在来源台账中找到。" if passed else f"正文引用了来源台账不存在的编号：{', '.join(f'[{item}]' for item in missing)}。",
        )

    def check_source_fields(self) -> None:
        items = self.source_items()
        missing: list[dict] = []
        for item in items:
            text = item.text()
            item_id = re.match(r"\s*\[(\d+)\]", text)
            has_url = any(
                node.attrs.get("href", "").startswith(("http://", "https://"))
                for node in item.find_all("a")
            )
            fields = {
                "id": bool(item_id),
                "url": has_url,
                "access_time": "访问时间" in text,
                "key_facts": "关键事实" in text,
            }
            if not all(fields.values()):
                missing.append({"path": item.path(), "fields": fields})
        passed = bool(items) and not missing
        self.add_result(
            "C7",
            "modes/concept.md:542-552",
            "来源台账字段完整",
            "PASS" if passed else "FAIL",
            "每条来源至少有编号、URL、访问时间、关键事实",
            {"source_count": len(items), "missing_fields": missing},
            [item["path"] for item in missing],
            "来源台账字段完整。" if passed else "至少一条来源缺少编号、URL、访问时间或关键事实说明。",
        )

    def check_tail_order(self) -> None:
        selectors = ["content", "disclaimer", "sources", "quality-check", "export-area"]
        nodes = [self.root.first(class_name=selector) for selector in selectors]
        present = {selector: bool(node) for selector, node in zip(selectors, nodes)}
        orders = [node.order for node in nodes if node]
        passed = all(present.values()) and orders == sorted(orders) and len(orders) == len(set(orders))
        self.add_result(
            "C8",
            "modes/concept.md:542-565",
            "报告尾部顺序",
            "PASS" if passed else "FAIL",
            ".content → .disclaimer → .sources → .quality-check → .export-area",
            {"present": present, "orders": orders},
            [node.path() for node in nodes if node] if not passed else [],
            "报告尾部顺序正确。" if passed else "报告尾部节点缺失或顺序不符合内容、免责声明、来源、质检、导出的约定。",
        )

    def check_concept_structure(self) -> None:
        checks = {
            "tldr": bool(self.root.first(class_name="tldr-text")),
            "dimension": bool(self.root.find_all(class_name="dimension")),
            "export_checkboxes": len(self.root.find_all(class_name="dim-cb")),
            "export_function": "function exportText" in self.html,
        }
        if self.mode == "concept":
            checks.update(
                {
                    "diagram": bool(self.root.find_all(class_name="diagram")),
                    "scenario_cards": len(self.root.find_all(class_name="scenario-card")),
                }
            )
            passed = all(
                [
                    checks["tldr"],
                    checks["dimension"],
                    checks["diagram"],
                    checks["scenario_cards"] >= 3,
                    checks["export_checkboxes"] >= 1,
                    checks["export_function"],
                ]
            )
            expected = "TL;DR、维度、架构图、>=3 场景卡、导出 checkbox、exportText 均存在"
            message = "概念报告核心结构完整。" if passed else "概念报告缺少一个或多个必需结构节点。"
        else:
            passed = all(
                [
                    checks["tldr"],
                    checks["dimension"],
                    checks["export_checkboxes"] >= 1,
                    checks["export_function"],
                ]
            )
            expected = "TL;DR、维度、导出 checkbox、exportText 均存在"
            message = "通用报告核心结构完整。" if passed else "通用报告缺少一个或多个必需结构节点。"
        self.add_result(
            "C9",
            "modes/concept.md:8-20",
            "报告核心结构",
            "PASS" if passed else "FAIL",
            expected,
            checks,
            [],
            message,
        )

    def check_self_check_leakage(self) -> None:
        text = self.content_text()
        found = [pattern for pattern in SELF_CHECK_PATTERNS if pattern in text]
        passed = not found
        self.add_result(
            "C10",
            "modes/concept.md:61-72",
            "内部自检不泄漏到正文",
            "PASS" if passed else "FAIL",
            "正文不得出现内部自检短语",
            {"matches": found},
            [self.content().path()] if found and self.content() else [],
            "正文未发现内部自检内容。" if passed else f"正文出现内部自检短语：{', '.join(found)}。",
        )

    def check_label_form(self) -> None:
        content = self.content()
        reliable_nodes = content.find_all(class_name="tag-reliable") if content else []
        inference_nodes = content.find_all(class_name="tag-inference") if content else []
        reliable_missing_ref = [
            node.path() for node in reliable_nodes if not re.search(r"\[\d+\]", node.text())
        ]
        mixed_labels = [
            node.path()
            for node in reliable_nodes + inference_nodes
            if "✓ 可靠" in node.text() and "△ 推断" in node.text()
        ]
        passed = not reliable_missing_ref and not mixed_labels
        self.add_result(
            "C11",
            "SKILL.md:93-112",
            "可信度标签形式",
            "PASS" if passed else "FAIL",
            "可靠标签带来源编号，可靠与推断标签不在同一标签节点混用",
            {
                "reliable_count": len(reliable_nodes),
                "inference_count": len(inference_nodes),
                "reliable_without_ref": reliable_missing_ref,
                "mixed_labels": mixed_labels,
            },
            reliable_missing_ref + mixed_labels,
            "可信度标签形式符合规则。" if passed else "发现没有来源编号的可靠标签或可靠/推断混用标签。",
        )

    def check_quality_self_report(self) -> None:
        node = self.root.first(class_name="quality-check")
        text = node.text() if node else ""
        self.add_result(
            "C12",
            "SKILL.md:133-143",
            "质检自报数值不作为扫描依据",
            "PASS",
            "扫描器使用 DOM 和调用参数，不信任质检文字中的自报数字",
            {"quality_text_present": bool(text), "ignored_self_report": True},
            [],
            "质检文字仅作为报告内容保留，扫描结论来自独立静态检查。",
        )

    def output(self) -> dict:
        failed = sum(result["status"] == "FAIL" for result in self.results)
        errors = sum(result["status"] == "ERROR" for result in self.results)
        passed = sum(result["status"] == "PASS" for result in self.results)
        verdict = "ERROR" if errors else "FAIL" if failed else "PASS"
        return {
            "schema_version": "1.0",
            "report_path": str(self.report_path),
            "scanner": "quick-cognition-quality-check@1.0",
            "summary": {
                "total": len(self.results),
                "passed": passed,
                "failed": failed,
                "errors": errors,
                "verdict": verdict,
            },
            "results": self.results,
        }


def error_output(report_path: Path, message: str) -> dict:
    return {
        "schema_version": "1.0",
        "report_path": str(report_path),
        "scanner": "quick-cognition-quality-check@1.0",
        "summary": {"total": 1, "passed": 0, "failed": 0, "errors": 1, "verdict": "ERROR"},
        "results": [
            {
                "id": "E0",
                "rule_source": "quality_check.py",
                "name": "读取或解析报告",
                "status": "ERROR",
                "expected": "可读取的 HTML 文件",
                "actual": None,
                "locations": [],
                "message": message,
            }
        ],
    }


def main(argv: Optional[list[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="generated HTML report to scan")
    parser.add_argument("--mode", choices=("concept", "generic"), default="concept")
    parser.add_argument("--search-count", type=int, default=None, help="actual number of web searches")
    args = parser.parse_args(argv)

    report_path = args.report.resolve()
    try:
        html = report_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        result = error_output(report_path, "报告文件不存在。")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2
    except UnicodeError as exc:
        result = error_output(report_path, f"报告不是有效的 UTF-8 HTML：{exc}")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2
    except OSError as exc:
        result = error_output(report_path, f"无法读取报告：{exc}")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    try:
        result = QualityChecker(html, report_path, args.mode, args.search_count).run()
    except Exception as exc:  # keep the CLI machine-readable on malformed input
        result = error_output(report_path, f"质检器运行失败：{exc}")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    print(json.dumps(result, ensure_ascii=False, indent=2))
    verdict = result["summary"]["verdict"]
    return 0 if verdict == "PASS" else 1 if verdict == "FAIL" else 2


if __name__ == "__main__":
    sys.exit(main())
