import re
import subprocess
import sys
from html import escape, unescape
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
HIGHLIGHT = SKILL / "scripts" / "highlight.py"
VALIDATE = SKILL / "scripts" / "validate.py"


def highlight(tmp_path, html, *python_args):
    target = tmp_path / "page.html"
    target.write_text(html)
    r = subprocess.run([sys.executable, *python_args, str(HIGHLIGHT), str(target)],
                       capture_output=True, text=True, check=False)
    return r, target.read_text()


def block(language, code):
    return f'<pre><code class="language-{language}">{code}</code></pre>'


def test_a_java_block_gets_token_spans(tmp_path):
    pytest.importorskip("pygments")
    r, html = highlight(tmp_path, block("java", "var x = &quot;a&quot;;"))
    assert r.returncode == 0, r.stderr
    assert '<span class="s">&quot;a&quot;</span>' in html
    assert html.startswith('<pre><code class="language-java"><span')
    assert html.endswith("</code></pre>")


def test_markup_inside_code_stays_escaped(tmp_path):
    pytest.importorskip("pygments")
    _, html = highlight(tmp_path, block("java", "List&lt;String&gt; a; // &lt;/code&gt;&lt;script&gt;"))
    assert "<script>" not in html
    assert "<String>" not in html


def test_running_twice_changes_nothing(tmp_path):
    pytest.importorskip("pygments")
    _, once = highlight(tmp_path, block("python", "def f():\n    return 1\n"))
    _, twice = highlight(tmp_path, once)
    assert twice == once


@pytest.mark.parametrize("code", ["\n\nint x;", "int x;\n\n", "\tList<String> a = \"&\";"])
def test_the_code_text_is_preserved(tmp_path, code):
    pytest.importorskip("pygments")
    _, page = highlight(tmp_path, block("java", escape(code)))
    assert "<span" in page
    assert unescape(re.sub(r"<[^>]+>", "", page)) == code


def test_an_unfilled_placeholder_still_fails_validation(tmp_path):
    pytest.importorskip("pygments")
    highlight(tmp_path, block("java", "{{TEST_CODE}}"))
    r = subprocess.run([sys.executable, "-I", str(VALIDATE), str(tmp_path / "page.html")],
                       capture_output=True, text=True, check=False)
    assert "unfilled placeholders: ['{{TEST_CODE}}']" in r.stdout


def test_the_last_line_is_coloured_without_a_final_newline(tmp_path):
    pytest.importorskip("pygments")
    _, html = highlight(tmp_path, block("diff", "- a\n+ b"))
    assert '<span class="gi">+ b</span></code>' in html


def test_a_block_without_a_language_is_left_alone(tmp_path):
    pytest.importorskip("pygments")
    source = "<pre><code>expected: 1</code></pre>"
    r, html = highlight(tmp_path, source)
    assert r.returncode == 0
    assert html == source
    assert r.stderr == ""


def test_an_unknown_language_warns_and_stays_plain(tmp_path):
    pytest.importorskip("pygments")
    source = block("nope", "a")
    r, html = highlight(tmp_path, source)
    assert r.returncode == 0
    assert html == source
    assert "WARN" in r.stderr
    assert "nope" in r.stderr


def test_unescaped_markup_is_left_for_the_validator(tmp_path):
    source = block("java", "List<String> a;")
    _, html = highlight(tmp_path, source)
    assert html == source


def test_missing_pygments_warns_and_leaves_the_page(tmp_path):
    source = block("java", "int x;")
    # -I -S drops site-packages, so the import fails.
    r, html = highlight(tmp_path, source, "-I", "-S")
    if r.returncode == 0 and html != source:
        pytest.skip("pygments is importable without site-packages")
    assert r.returncode == 0, r.stderr
    assert html == source
    assert "WARN: Pygments" in r.stderr


def test_a_file_that_is_not_a_page_is_refused(tmp_path):
    target = tmp_path / "notes.md"
    target.write_text(block("java", "int x;"))
    r = subprocess.run([sys.executable, "-I", str(HIGHLIGHT), str(target)],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 2
    assert "not an .html file" in r.stderr
    assert target.read_text() == block("java", "int x;")


def test_a_missing_page_exits_2(tmp_path):
    r = subprocess.run([sys.executable, "-I", str(HIGHLIGHT), str(tmp_path / "absent.html")],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 2
    assert r.stderr.startswith("highlight: cannot read")
