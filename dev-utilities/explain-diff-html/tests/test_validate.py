import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
VALIDATE = SKILL / "scripts" / "validate.py"
TEMPLATE = SKILL / "assets" / "template.html"


def validate(*args, path_env=None):
    env = None if path_env is None else {"PATH": path_env}
    return subprocess.run([sys.executable, "-I", str(VALIDATE), *args],
                          capture_output=True, text=True, env=env, check=False)


def page(tmp_path, html):
    target = tmp_path / "page.html"
    target.write_text(html)
    return str(target)


def test_template_passes_in_template_mode():
    r = validate("--template", str(TEMPLATE))
    assert r.returncode == 0, r.stdout


def test_missing_node_warns_without_failing_a_correct_page():
    r = validate("--template", str(TEMPLATE), path_env="/nonexistent")
    assert r.returncode == 0, r.stdout
    assert "WARN: node not found" in r.stderr
    assert r.stdout == "OK\n"


def test_missing_node_still_checks_the_quiz_script(tmp_path):
    html = TEMPLATE.read_text().replace("querySelectorAll('.quiz-q')", "querySelectorAll('.other')")
    r = validate("--template", page(tmp_path, html), path_env="/nonexistent")
    assert r.returncode == 1
    assert "quiz script is missing" in r.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_broken_script_fails(tmp_path):
    html = TEMPLATE.read_text().replace("</body>", "<script>function (</script></body>")
    r = validate("--template", page(tmp_path, html))
    assert r.returncode == 1
    assert "fails node --check" in r.stdout


def test_placeholders_fail_outside_template_mode():
    r = validate(str(TEMPLATE))
    assert r.returncode == 1


def test_a_filled_page_needs_the_shared_theme(tmp_path):
    bare = validate(page(tmp_path, TEMPLATE.read_text()))
    assert "shared theme missing" in bare.stdout
    render = SKILL.parent / "to-html" / "scripts" / "render.py"
    target = page(tmp_path, TEMPLATE.read_text())
    subprocess.run([sys.executable, "-I", str(render), "theme", target], check=True)
    assert "shared theme missing" not in validate(target).stdout


def test_a_theme_marker_without_the_theme_is_not_enough(tmp_path):
    marker = "<!-- ustekai-theme:start -->\n<style>"
    html = TEMPLATE.read_text().replace("<style>", marker, 1)
    assert "shared theme missing" in validate(page(tmp_path, html)).stdout


@pytest.mark.parametrize(("old", "new", "problem"), [
    ('<h2 id="intuition">2. Intuition</h2>', '<div><h2 id="intuition">2. Intuition</h2></div>',
     "section-header without a direct <h2>"),
    ('<div class="subsection-header"><h3 id="background-broad">The broad picture</h3></div>',
     '<div class="subsection-header"></div><h3 id="background-broad">The broad picture</h3>',
     "subsection-header without a direct <h3>"),
    ('<button class="mark-read-btn" type="button" data-section="quiz">Mark as read</button>', "",
     "without a .mark-read-btn as its last child: ['sec-quiz']"),
])
def test_blocks_the_page_script_cannot_drive_fail(tmp_path, old, new, problem):
    source = TEMPLATE.read_text()
    assert old in source
    r = validate("--template", page(tmp_path, source.replace(old, new)))
    assert r.returncode == 1
    assert problem in r.stdout


def test_a_placeholder_in_a_span_attribute_fails(tmp_path):
    html = TEMPLATE.read_text().replace("</body>", '<span title="{{TOOLTIP}}">a</span></body>')
    r = validate(page(tmp_path, html))
    assert "{{TOOLTIP}}" in r.stdout


def test_wrong_argument_count_prints_usage():
    assert validate().returncode == 2


def test_a_missing_page_exits_2_naming_it(tmp_path):
    r = validate(str(tmp_path / "absent.html"))
    assert r.returncode == 2
    assert r.stderr.startswith(f"validate: cannot read {tmp_path / 'absent.html'}")
    assert r.stdout == ""


def test_code_div_problems_are_listed_in_a_stable_order(tmp_path):
    divs = '<div class="snippet zz">a</div><div class="diffy">b</div></body>'
    r = validate("--template", page(tmp_path, TEMPLATE.read_text().replace("</body>", divs)))
    assert r.returncode == 1
    assert r.stdout.index("div.diffy") < r.stdout.index("div.snippet zz")
