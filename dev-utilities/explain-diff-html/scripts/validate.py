#!/usr/bin/env python3
"""Validate a generated explain-diff page; exit 1 listing every problem found.

--template tolerates {{PLACEHOLDER}} markers.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from html.parser import HTMLParser
from pathlib import Path

VOID = frozenset({"meta", "link", "br", "hr", "img", "input", "area", "base", "col", "embed", "source", "track", "wbr"})
SCRIPT = re.compile(r"<script[^>]*>(.*?)</script>", re.DOTALL)
SECTION = re.compile(r'<section class="page-section" id="sec-([a-z0-9-]+)" data-section="([a-z0-9-]+)">')
SUBSECTION = re.compile(r'<div class="subsection" id="subsec-([a-z0-9-]+)" data-subsection="([a-z0-9-]+)">')
NAV_OPEN = '<nav id="sidebar"'
USAGE = "Validate a generated explain-diff page; exit 1 listing every problem found."

Check = Callable[[str], list[str]]


class Structure(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.stack: list[tuple[str, int]] = []
        self.errors: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in VOID:
            self.stack.append((tag, self.getpos()[0]))

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID:
            return
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()
            return
        top = self.stack[-1] if self.stack else None
        self.errors.append(f"line {self.getpos()[0]}: </{tag}> but open element is {top}")
        if any(t == tag for t, _ in self.stack):
            while self.stack.pop()[0] != tag:
                pass


class Tree(HTMLParser):
    """Elements as (tag, attributes, children), for checks on direct children."""

    def __init__(self) -> None:
        super().__init__()
        self.root: tuple[str, dict, list] = ("", {}, [])
        self.stack = [self.root]
        self.nodes: list[tuple[str, dict, list]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = (tag, dict(attrs), [])
        self.stack[-1][2].append(node)
        self.nodes.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        open_tags = [node[0] for node in self.stack]
        if tag in open_tags[1:]:
            del self.stack[len(open_tags) - 1 - open_tags[::-1].index(tag):]


def _has_class(node: tuple[str, dict, list], name: str) -> bool:
    return name in (node[1].get("class") or "").split()


def _has_heading(block: tuple[str, dict, list], header: str, heading: str) -> bool:
    return any(child[0] == heading for part in block[2] if _has_class(part, header) for child in part[2])


def _block_problems(nodes: list, kind: str, header: str, heading: str) -> list[str]:
    blocks = [node for node in nodes if _has_class(node, kind)]
    errors = [f"{header} without a direct <{heading}>: {b[1].get('id')}" for b in blocks if not _has_heading(b, header, heading)]
    loose = [b[1].get("id") for b in blocks if not (b[2] and _has_class(b[2][-1], "mark-read-btn"))]
    return errors + ([f"{kind} without a .mark-read-btn as its last child: {loose}"] if loose else [])


def check_blocks(html: str) -> list[str]:
    tree = Tree()
    tree.feed(strip_comments(html))
    tree.close()
    return [*_block_problems(tree.nodes, "page-section", "section-header", "h2"),
            *_block_problems(tree.nodes, "subsection", "subsection-header", "h3")]


def strip_comments(html: str) -> str:
    return re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)


def without_pre(html: str) -> str:
    return re.sub(r"<pre\b.*?</pre>", "", html, flags=re.DOTALL)


def check_structure(html: str) -> list[str]:
    parser = Structure()
    parser.feed(strip_comments(html))
    parser.close()
    return parser.errors + [f"unclosed <{t}> opened at line {n}" for t, n in parser.stack]


def check_quiz(html: str) -> list[str]:
    has_script = any("querySelectorAll('.quiz-q')" in body for body in SCRIPT.findall(html))
    return ["quiz questions present but the quiz script is missing"] if 'class="quiz-q"' in html and not has_script else []


def _node_check(node: str, body: str) -> str | None:
    """Up to four lines of `node --check` stderr, joined by " | ", for a failing script; None when it parses."""
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".js", delete=False) as handle:
        handle.write(body)
    try:
        done = subprocess.run([node, "--check", handle.name], capture_output=True, text=True, check=False)
    finally:
        Path(handle.name).unlink()
    return " | ".join(done.stderr.strip().splitlines()[:4]) if done.returncode else None


def check_syntax(html: str) -> list[str]:
    node = shutil.which("node")
    if not node:
        print("WARN: node not found: script syntax not checked", file=sys.stderr)
        return []
    failures = ((i, _node_check(node, body)) for i, body in enumerate(SCRIPT.findall(html), start=1))
    return [f"script block {i} fails node --check: {detail}" for i, detail in failures if detail is not None]


def _ids(page: str, nav: str) -> list[str]:
    all_ids = re.findall(r'\sid="([^"]+)"', page)
    duplicates = [f"duplicate id: {i}" for i, n in sorted(Counter(all_ids).items()) if n > 1]
    missing = set(re.findall(r'href="#([^"]+)"', nav)) - set(all_ids)
    return duplicates + ([f"sidebar links with no matching id: {sorted(missing)}"] if missing else [])


def _wrappers(page: str) -> list[str]:
    secs, subs = SECTION.findall(page), SUBSECTION.findall(page)
    errors = [f"wrapper id/data attribute mismatch: {a} vs {b}" for a, b in secs + subs if a != b]
    n_secs, n_subs = page.count('<section class="page-section"'), page.count('<div class="subsection"')
    if len(secs) != n_secs:
        errors.append(f"{n_secs - len(secs)} page-section tag(s) missing id or data-section")
    if len(subs) != n_subs:
        errors.append(f"{n_subs - len(subs)} subsection tag(s) missing id or data-subsection")
    return errors


def _nav_matches_page(page: str, nav: str) -> list[str]:
    nav_secs = re.findall(r'class="sidebar-item"[^>]*data-section="([^"]+)"', nav)
    nav_subs = re.findall(r'data-subsection="([^"]+)"', nav)
    page_secs = [b for _, b in SECTION.findall(page)]
    page_subs = [b for _, b in SUBSECTION.findall(page)]
    errors = [] if nav_secs == page_secs else [f"sidebar sections {nav_secs} differ from page sections {page_secs}"]
    return errors + ([] if sorted(nav_subs) == sorted(page_subs) else ["sidebar subitems differ from page subsections"])


def _headings(page: str) -> list[str]:
    errors = [f"<{tag}> without its own id" for tag, attrs in re.findall(r"<(h[23])\b([^>]*)>", page) if 'id="' not in attrs]
    nums = [int(m) for m in re.findall(r"<h2[^>]*>\s*(\d+)\.", page)]
    return errors + ([f"h2 numbering not sequential: {nums}"] if nums and nums != list(range(1, len(nums) + 1)) else [])


def check_sidebar(html: str) -> list[str]:
    page = strip_comments(html)
    start = page.find(NAV_OPEN)
    if start < 0:
        return ['missing <nav id="sidebar">']
    end = page.find("</nav>", start)
    if end < 0:
        return ["sidebar <nav> is never closed"]
    nav = page[start:end]
    return [*_ids(page, nav), *_wrappers(page), *_nav_matches_page(page, nav), *_headings(page)]


def check_placeholders(html: str) -> list[str]:
    # highlight.py splits a placeholder left in a code block into token spans.
    text = re.sub(r"</?span\b[^>]*>", "", html)
    unfilled = sorted(set(re.findall(r"[{][{][A-Z_]+[}][}]", html + text)))
    return [f"unfilled placeholders: {unfilled}"] if unfilled else []


def check_theme(html: str) -> list[str]:
    block = re.search(r"<!-- ustekai-theme:start -->(.*?)<!-- ustekai-theme:end -->", html, re.DOTALL)
    complete = block and "color-scheme: light dark" in block[1] and "'theme-toggle'" in block[1]
    return [] if complete else ["shared theme missing: run to-html/scripts/render.py theme <page.html>"]


def check_pre_escaped(html: str) -> list[str]:
    blocks = (re.sub(r"</?(?:code|span)\b[^>]*>", "", b) for b in re.findall(r"<pre\b[^>]*>(.*?)</pre>", html, re.DOTALL))
    if any(re.search(r"<[A-Za-z!/]", raw) for raw in blocks):
        return ["unescaped HTML inside <pre>: html.escape code and captured output"]
    return []


def check_links(html: str) -> list[str]:
    return ['placeholder links: href="" or href="#"'] if re.search(r'href=""|href="#"', without_pre(html)) else []


def check_storage_key(html: str) -> list[str]:
    key = re.search(r"explain-diff-read-sections:([^']*)'", html)
    return [] if key and key.group(1).strip() else ["localStorage key has no page-unique slug"]


def _styled_as_pre(cls: str, css: str) -> bool:
    return re.search(r"\." + re.escape(cls.split()[0]) + r"\s*\{[^}]*white-space:\s*pre", css) is not None


def check_code_divs(html: str) -> list[str]:
    css = "".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.DOTALL))
    classes = sorted(set(re.findall(r'<div class="([^"]*(?:code|snippet|diff)[^"]*)"', html)))
    return [f"div.{cls} used as a code block without white-space: pre/pre-wrap" for cls in classes if not _styled_as_pre(cls, css)]


def checks(allow_placeholders: bool) -> tuple[Check, ...]:
    placeholders: tuple[Check, ...] = () if allow_placeholders else (check_placeholders, check_theme)
    return (check_structure, check_quiz, check_syntax, check_sidebar, check_blocks, *placeholders,
            check_pre_escaped, check_links, check_storage_key, check_code_divs)


def problems(html: str, allow_placeholders: bool) -> list[str]:
    return [problem for check in checks(allow_placeholders) for problem in check(html)]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=USAGE)
    parser.add_argument("page", type=Path, help="the generated HTML page")
    parser.add_argument("--template", action="store_true", help="tolerate {{PLACEHOLDER}} markers")
    return parser


def main(argv: list[str]) -> int:
    args = _parser().parse_args(argv)
    try:
        html = args.page.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        print(f"validate: cannot read {args.page}: {error}", file=sys.stderr)
        return 2
    found = problems(html, args.template)
    for problem in found:
        print("FAIL:", problem)
    print("OK" if not found else f"{len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
