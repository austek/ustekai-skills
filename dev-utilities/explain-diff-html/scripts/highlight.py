#!/usr/bin/env python3
"""Colour each HTML-escaped <pre><code class="language-X"> block of a page in place, using Pygments."""
from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

try:
    from pygments import highlight
    from pygments.formatters import HtmlFormatter
    from pygments.lexers import get_lexer_by_name
    from pygments.util import ClassNotFound
except ImportError:
    highlight = None

# A block that holds any tag is either highlighted already or unescaped, so it must not match.
BLOCK = re.compile(r'(<pre><code class="language-([\w+#.-]+)">)([^<]*)(</code></pre>)')


def _coloured(match: re.Match[str]) -> str:
    opening, language, code, closing = match.groups()
    try:
        lexer = get_lexer_by_name(language, stripnl=False)
    except ClassNotFound:
        print(f"WARN: no highlighter for language '{language}': block left plain", file=sys.stderr)
        return match[0]
    return opening + _spans(html.unescape(code), lexer) + closing


def _spans(source: str, lexer) -> str:
    spans = highlight(source, lexer, HtmlFormatter(nowrap=True))
    return spans if source.endswith("\n") else spans.removesuffix("\n")


def highlighted(page: str) -> str:
    if highlight is None:
        print("WARN: Pygments not installed: code left plain", file=sys.stderr)
        return page
    return BLOCK.sub(_coloured, page)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", type=Path, help="the filled HTML page")
    args = parser.parse_args(argv)
    if args.page.resolve().suffix != ".html":
        print(f"highlight: not an .html file: {args.page}", file=sys.stderr)
        return 2
    try:
        page = args.page.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        print(f"highlight: cannot read {args.page}: {error}", file=sys.stderr)
        return 2
    args.page.write_text(highlighted(page), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
