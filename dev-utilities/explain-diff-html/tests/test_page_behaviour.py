"""Drive the filled template in a headless browser."""
import html
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
TEMPLATE = SKILL / "assets" / "template.html"
RENDER = SKILL.parent / "to-html" / "scripts" / "render.py"
BROWSER = next(filter(None, map(shutil.which, ("google-chrome", "chromium", "chromium-browser"))), None)

# CI must not go green with these tests skipped.
pytestmark = pytest.mark.skipif(BROWSER is None and "CI" not in os.environ, reason="no headless browser installed")

TALL = '<div style="height:1500px"></div>'
TALL_SUBSECTIONS = {"{{BROAD_BACKGROUND}}": TALL, "{{NARROW_BACKGROUND}}": TALL, "{{INTUITION}}": TALL}

HELPERS = """
document.documentElement.style.scrollBehavior = 'auto';  // the probe reads positions right after a scroll
var q = function (s) { return document.querySelector(s); };
var state = function () {
  return [].map.call(arguments, function (id) {
    var c = document.getElementById(id).classList;
    return (c.contains('is-collapsed') ? 'C' : 'O') + (c.contains('is-read') ? 'R' : '-');
  }).join(' ');
};
var all = function () { return state('sec-background', 'subsec-background-broad', 'subsec-background-narrow'); };
var mark = function (kind, id) { return q('.mark-read-btn[data-' + kind + '="' + id + '"]'); };
var fold = function (id) { return q('#' + id + ' .fold'); };
"""


def run(tmp_path, script, width=1280, fill=None, saved=None):
    """Return the values the script pushed to `out`, joined by ' | '.

    `fill` replaces template text, and `saved` seeds the stored read progress.
    """
    assert BROWSER, "no headless browser installed"
    page = tmp_path / "page.html"
    probe = (f"<script>window.addEventListener('load', function () {{ {HELPERS} var out = []; {script}\n"
             "document.body.setAttribute('data-probe', out.join(' | ')); });</script></body>")
    source = TEMPLATE.read_text()
    for old, new in (fill or {}).items():
        source = source.replace(old, new)
    if saved:
        seed = f"<script>localStorage.setItem('explain-diff-read-sections:{{{{SLUG}}}}', '{saved}')</script></head>"
        source = source.replace("</head>", seed)
    page.write_text(source.replace("</body>", probe))
    subprocess.run([sys.executable, "-I", str(RENDER), "theme", str(page)], check=True)
    dom = subprocess.run(
        [BROWSER, "--headless", "--disable-gpu", "--no-sandbox", f"--user-data-dir={tmp_path / 'profile'}",
         f"--window-size={width},900", "--virtual-time-budget=3000", "--dump-dom", page.as_uri()],
        capture_output=True, text=True, timeout=60, check=True).stdout
    found = re.search(r'data-probe="([^"]*)"', dom)
    assert found, "the page script failed before the probe finished"
    return html.unescape(found[1])


def test_a_heading_folds_without_marking_read(tmp_path):
    out = run(tmp_path, """
        fold('background-broad').click();
        out.push(all(), fold('background-broad').getAttribute('aria-expanded'));
        fold('background-broad').click();
        out.push(all(), fold('background-broad').getAttribute('aria-expanded'));
    """)
    assert out == "O- C- O- | false | O- O- O- | true"


def test_buttons_sit_at_the_end_of_their_block(tmp_path):
    out = run(tmp_path, """
        out.push(q('#sec-background').lastElementChild.dataset.section);
        out.push(q('#subsec-background-broad').lastElementChild.dataset.subsection);
    """)
    assert out == "background | background-broad"


def test_button_labels_follow_the_scope_and_state(tmp_path):
    out = run(tmp_path, """
        var sub = mark('subsection', 'background-broad'), sec = mark('section', 'intuition');
        out.push(sub.getAttribute('aria-label'), sec.getAttribute('aria-label'), sub.title);
        sub.click();
        out.push(sub.getAttribute('aria-label'), getComputedStyle(sub).display);
    """)
    assert out == ("Mark subsection as read | Mark whole section as read | Mark subsection as read"
                   " | Mark subsection as unread | flex")


def test_a_folded_unread_block_hides_its_button(tmp_path):
    out = run(tmp_path, """
        fold('background-broad').click();
        out.push(getComputedStyle(mark('subsection', 'background-broad')).display);
    """)
    assert out == "none"


def test_reading_every_subsection_closes_the_section(tmp_path):
    out = run(tmp_path, """
        mark('subsection', 'background-narrow').click();
        out.push(all());
        mark('subsection', 'background-broad').click();
        out.push(all());
    """)
    assert out == "O- O- CR | CR CR CR"


def test_folding_unread_subsections_keeps_the_section_open(tmp_path):
    out = run(tmp_path, """
        fold('background-broad').click(); fold('background-narrow').click();
        out.push(all());
    """)
    assert out == "O- C- C-"


def test_reopening_a_read_section_opens_its_subsections(tmp_path):
    out = run(tmp_path, """
        mark('section', 'background').click();
        fold('background').click();
        out.push(all());
        fold('background-broad').click(); fold('background-narrow').click();
        out.push(all());
    """)
    assert out == "OR OR OR | CR CR CR"


def test_unmarking_opens_the_block_again(tmp_path):
    out = run(tmp_path, """
        mark('section', 'background').click();
        mark('section', 'background').click();
        out.push(all());
    """)
    assert out == "O- O- O-"


def test_reset_clears_state_and_opens_everything(tmp_path):
    out = run(tmp_path, """
        mark('section', 'background').click(); fold('intuition').click();
        q('#resetProgress').click();
        out.push(all(), state('sec-intuition'), fold('intuition').getAttribute('aria-expanded'));
    """)
    assert out == "O- O- O- | O- | true"


@pytest.mark.parametrize("width", [800, 1400])
def test_theme_toggle_stays_pinned_on_the_left(tmp_path, width):
    out = run(tmp_path, """
        var t = q('.theme-toggle');
        out.push(getComputedStyle(t).position, String(t.getBoundingClientRect().left < 100));
    """, width=width)
    assert out == "fixed | true"


def test_a_link_in_a_heading_stays_outside_the_fold_button(tmp_path):
    out = run(tmp_path, """
        var a = q('#intuition a');
        a.addEventListener('click', function (e) { e.preventDefault(); });
        a.click();
        out.push(state('sec-intuition'), String(a.closest('button') === null), fold('intuition').textContent);
    """, fill={"2. Intuition</h2>": '2. Intuition <a href="https://example.com">PR 1</a></h2>'})
    assert out == "O- | true | 2. Intuition "


def test_a_fold_button_left_without_text_is_named(tmp_path):
    out = run(tmp_path, "out.push(fold('intuition').getAttribute('aria-label'));",
              fill={"2. Intuition</h2>": '<a href="https://example.com">PR 1</a> Intuition</h2>'})
    assert out == "PR 1 Intuition"


def test_reading_is_saved(tmp_path):
    out = run(tmp_path, """
        mark('section', 'intuition').click();
        out.push(localStorage.getItem('explain-diff-read-sections:{{SLUG}}'));
    """)
    assert out == '["section:intuition"]'


def test_saved_progress_is_restored(tmp_path):
    out = run(tmp_path, "out.push(all(), state('sec-intuition'));",
              saved='["section:intuition","subsection:background-broad"]')
    assert out == "O- CR O- | CR"


def test_a_sidebar_link_opens_a_closed_read_section(tmp_path):
    out = run(tmp_path, """
        mark('section', 'background').click();
        q('#sidebar a[href="#background"]').click();
        out.push(all());
    """)
    assert out == "OR OR OR"


def test_reopening_an_unread_section_keeps_its_folded_subsections(tmp_path):
    out = run(tmp_path, """
        fold('background-broad').click(); fold('background').click(); fold('background').click();
        out.push(all());
    """)
    assert out == "O- C- O-"


@pytest.mark.parametrize("read", [False, True])
def test_folding_the_last_subsection_keeps_the_reader_in_place(tmp_path, read):
    out = run(tmp_path, ("mark('section', 'background').click(); fold('background').click();" if read else "") + """
        fold('background-broad').click();
        window.scrollTo(0, q('#subsec-background-narrow').offsetTop + 900);
        fold('background-narrow').click();
        var block = q('""" + ("#sec-background" if read else "#subsec-background-narrow") + """');
        var top = block.getBoundingClientRect().top;
        out.push(String(top >= -1 && top < 120));    """, fill=TALL_SUBSECTIONS)
    assert out == "true"


def test_a_subsection_header_sticks_below_the_section_header(tmp_path):
    out = run(tmp_path, """
        window.scrollTo(0, 800);
        var sec = q('#sec-background > .section-header').getBoundingClientRect();
        var sub = q('#subsec-background-broad > .subsection-header').getBoundingClientRect();
        out.push(String(Math.abs(sub.top - sec.bottom) < 2));
    """, fill=TALL_SUBSECTIONS)
    assert out == "true"


@pytest.mark.parametrize("width", [800, 1280])
def test_long_names_do_not_widen_the_page(tmp_path, width):
    name = "a" * 300
    out = run(tmp_path, "out.push(String(document.documentElement.scrollWidth <= window.innerWidth));",
              width=width, fill={"{{FINDING}}": name, "{{LAYER}}": name, "{{TEST_NAME}}": name})
    assert out == "true"


def test_each_button_state_has_its_own_icon(tmp_path):
    out = run(tmp_path, """
        var icon = function (b) { return b.querySelector('path').getAttribute('d'); };
        var sub = mark('subsection', 'background-broad'), sec = mark('section', 'intuition');
        var seen = [icon(sub), icon(sec)];
        sub.click(); seen.push(icon(sub));
        out.push(String(new Set(seen).size));
    """)
    assert out == "3"
