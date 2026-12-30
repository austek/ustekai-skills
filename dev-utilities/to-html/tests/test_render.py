import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
RENDER = SKILL / "scripts" / "render.py"
EXPLAIN_TEMPLATE = SKILL.parent / "explain-diff-html" / "assets" / "template.html"


def render(*args):
    return subprocess.run([sys.executable, "-I", str(RENDER), *args], capture_output=True, text=True, check=False)


def build(tmp_path, body, title="Report"):
    source, out = tmp_path / "body.html", tmp_path / "nested" / "page.html"
    source.write_text(body)
    result = render("page", "--title", title, "--out", str(out), str(source))
    assert result.returncode == 0, result.stderr
    return out.read_text()


def test_page_wraps_the_body_with_the_theme(tmp_path):
    html = build(tmp_path, "<h1>Hello</h1>")
    assert "<h1>Hello</h1>" in html
    assert "color-scheme: light dark" in html
    assert "ustekai-theme" in html


def test_page_escapes_the_title(tmp_path):
    assert "<title>a &lt;b&gt; &amp; c</title>" in build(tmp_path, "x", title="a <b> & c")


def test_placeholders_in_the_body_stay_literal(tmp_path):
    assert "<p>{{TITLE}}</p>" in build(tmp_path, "<p>{{TITLE}}</p>")


def test_meta_tags_are_added_and_escaped(tmp_path):
    source, out = tmp_path / "b.html", tmp_path / "p.html"
    source.write_text("x")
    result = render("page", "--title", "t", "--meta", 'primer-commit=a"b', "--out", str(out), str(source))
    assert result.returncode == 0, result.stderr
    assert '<meta name="primer-commit" content="a&quot;b">' in out.read_text()


def test_meta_without_a_value_fails(tmp_path):
    source = tmp_path / "b.html"
    source.write_text("x")
    result = render("page", "--title", "t", "--meta", "nope", "--out", str(tmp_path / "p.html"), str(source))
    assert result.returncode == 2
    assert not (tmp_path / "p.html").exists()


def test_page_loads_nothing_from_the_network(tmp_path):
    html = build(tmp_path, "x")
    assert "http://" not in html
    assert "https://" not in html


def test_theme_goes_before_page_styles_so_the_page_can_override(tmp_path):
    target = tmp_path / "p.html"
    target.write_text("<html><head><style>.own{}</style></head><body></body></html>")
    assert render("theme", str(target)).returncode == 0
    html = target.read_text()
    assert html.index("color-scheme: light dark") < html.index(".own{}")


def test_theme_is_idempotent(tmp_path):
    target = tmp_path / "p.html"
    target.write_text(EXPLAIN_TEMPLATE.read_text())
    first = render("theme", str(target))
    assert first.returncode == 0, first.stderr
    once = target.read_text()
    second = render("theme", str(target))
    assert second.returncode == 0, second.stderr
    assert target.read_text() == once


@pytest.mark.parametrize(
    ("head", "page_style"),
    [
        ('<script>const s = "<style>p{}</style>";</script><style>.own{}</style></head>', "<style>.own{}"),
        ('<!-- <style> --><link rel="stylesheet" href="own.css"></head>', '<link rel="stylesheet"'),
        ("<title>t</title></HEAD >", "</HEAD >"),
        ("<noscript><style>p{}</style></noscript><style>.own{}</style></head>", "<style>.own{}"),
        ('<template><link rel="stylesheet" href="t.css"></template></head>', "</head>"),
    ],
)
def test_theme_goes_before_the_first_real_stylesheet_or_head_end(tmp_path, head, page_style):
    target = tmp_path / "p.html"
    target.write_text(f"<html>\n<head>\n{head}\n<body></body></html>")
    result = render("theme", str(target))
    assert result.returncode == 0, result.stderr
    themed = target.read_text()
    start, end = themed.index("<!-- ustekai-theme:start -->"), themed.index("<!-- ustekai-theme:end -->\n")
    assert themed[end:].startswith(f"<!-- ustekai-theme:end -->\n{page_style}")
    assert themed[:start] + themed[end + len("<!-- ustekai-theme:end -->\n"):] == f"<html>\n<head>\n{head}\n<body></body></html>"


def test_theme_without_a_head_fails_and_leaves_the_file(tmp_path):
    target = tmp_path / "p.html"
    target.write_text("<p>no head</p>")
    result = render("theme", str(target))
    assert result.returncode == 2
    assert "</head>" in result.stderr
    assert target.read_text() == "<p>no head</p>"


def test_missing_input_fails_without_a_traceback(tmp_path):
    result = render("theme", str(tmp_path / "absent.html"))
    assert result.returncode == 2
    assert "Traceback" not in result.stderr
