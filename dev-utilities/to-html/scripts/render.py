#!/usr/bin/env python3
"""Build themed, self-contained HTML pages, or add the shared theme to an existing page."""
from __future__ import annotations

import argparse
import html
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
START, END = "<!-- ustekai-theme:start -->", "<!-- ustekai-theme:end -->"
BLOCK = re.compile(re.escape(START) + r".*?" + re.escape(END) + r"\n?", re.DOTALL)
INACTIVE = {"noscript", "template"}


def _asset(name: str) -> str:
    return (ASSETS / name).read_text(encoding="utf-8")


def theme_block() -> str:
    return f"{START}\n<style>\n{_asset('theme.css')}</style>\n<script>\n{_asset('theme.js')}</script>\n{END}\n"


class _Anchors(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.inactive = 0
        self.stylesheet: tuple[int, int] | None = None
        self.head_end: tuple[int, int] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        rel = (dict(attrs).get("rel") or "").lower().split()
        if tag in INACTIVE:
            self.inactive += 1
        elif not self.inactive and (tag == "style" or (tag == "link" and "stylesheet" in rel)):
            self.stylesheet = self.stylesheet or self.getpos()

    def handle_endtag(self, tag: str) -> None:
        if tag in INACTIVE:
            self.inactive -= 1
        elif tag == "head" and not self.inactive:
            self.head_end = self.head_end or self.getpos()


def _insertion_point(page: str) -> int:
    anchors = _Anchors()
    anchors.feed(page)
    anchors.close()
    if anchors.head_end is None:
        raise ValueError("page has no </head>")
    line, column = min(anchors.stylesheet or anchors.head_end, anchors.head_end)
    return sum(len(text) + 1 for text in page.split("\n")[:line - 1]) + column


def themed(page: str) -> str:
    """Place the theme ahead of the page's own styles, replacing any earlier copy.

    Raises ValueError when the page has no </head>.
    """
    bare = BLOCK.sub("", page)
    point = _insertion_point(bare)
    return bare[:point] + theme_block() + bare[point:]


def _meta_tag(pair: str) -> str:
    name, separator, value = pair.partition("=")
    if not name or not separator:
        raise ValueError(f"--meta wants NAME=VALUE, got {pair!r}")
    return f'<meta name="{html.escape(name)}" content="{html.escape(value)}">\n'


def build(title: str, body: str, meta: list[str] | None = None) -> str:
    values = {"TITLE": html.escape(title), "META": "".join(map(_meta_tag, meta or [])), "BODY": body}
    return themed(re.sub(r"\{\{(TITLE|META|BODY)\}\}", lambda m: values[m[1]], _asset("page.html")))


def cmd_page(args: argparse.Namespace) -> Path:
    content = build(args.title, args.body.read_text(encoding="utf-8"), args.meta)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(content, encoding="utf-8")
    return args.out


def cmd_theme(args: argparse.Namespace) -> Path:
    args.page.write_text(themed(args.page.read_text(encoding="utf-8")), encoding="utf-8")
    return args.page


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    page = commands.add_parser("page", help="wrap an HTML body fragment in a full page")
    page.add_argument("--title", required=True)
    page.add_argument("--out", required=True, type=Path)
    page.add_argument("--meta", action="append", metavar="NAME=VALUE", help="add a <meta> tag; repeatable")
    page.add_argument("body", type=Path)
    page.set_defaults(run=cmd_page)
    theme = commands.add_parser("theme", help="add the shared theme to an existing page, in place")
    theme.add_argument("page", type=Path)
    theme.set_defaults(run=cmd_theme)
    return parser


def main(argv: list[str]) -> int:
    args = _parser().parse_args(argv)
    try:
        written = args.run(args)
    except (OSError, ValueError) as error:
        print(f"render: {error}", file=sys.stderr)
        return 2
    print(written)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
