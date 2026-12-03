import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from strip_comments import get_syntax, strip_source


def strip(name, source):
    return strip_source(source, get_syntax(Path(name)))


@pytest.mark.parametrize("code", [
    "path.replace(/\\/*$/, '')\n",
    "const re = /https?:\\/\\//\n",
    "if (x) return /[/*]+/.test(s)\n",
    "const a = /\\/*/\nconst b = 2\n",
])
def test_regex_literal_is_not_a_comment(code):
    assert strip("a.ts", code) == code


@pytest.mark.parametrize("source, expected", [
    ("x = a / 2 // half\n", "x = a / 2 \n"),
    ("x = (a) / b /* c */\n", "x = (a) / b \n"),
    ("i++ / 2 // c\n", "i++ / 2 \n"),
    ("<a>x</a> // c\n", "<a>x</a> \n"),
    ("<A x={1} /> // c\n", "<A x={1} /> \n"),
    ("x = /re/g // c\n", "x = /re/g \n"),
])
def test_comments_around_division_regex_and_jsx_are_still_removed(source, expected):
    assert strip("a.tsx", source) == expected


@pytest.mark.parametrize("code", [
    "if [ $# -eq 0 ]; then\n",
    "n=${#items[@]}\n",
    "base=${p##*/}\n",
    "rest=${var#prefix}\n",
])
def test_shell_hash_inside_a_word_is_code(code):
    assert strip("a.sh", code) == code


def test_shell_and_yaml_comments_are_still_removed():
    assert strip("a.sh", "# top\nls # tail\ncd x;# after\n") == "ls \ncd x;\n"
    assert strip("a.yaml", "url: a#b # tail\n") == "url: a#b \n"


def test_python_hash_without_a_space_is_still_a_comment():
    assert strip("a.py", "x = 1#c\n") == "x = 1\n"


@pytest.mark.parametrize("name", ["a.pl", "a.pm"])
def test_perl_last_index_sigil_is_code_and_comments_still_go(name):
    assert strip(name, "my $n = $#array; # count\n") == "my $n = $#array; \n"
    assert strip(name, "my $m = $#{$ref};\n") == "my $m = $#{$ref};\n"
    assert strip(name, "my $p = $$; # pid\nprint 1;# c\n") == "my $p = $$; \nprint 1;\n"


@pytest.mark.parametrize("name, source", [
    ("a.lua", "a = 1\n--[[\n  explanation text\n]]\nb = 2\n"),
    ("a.lua", "a = 1\n--[==[\n ]] still\n]==]\nb = 2\n"),
    ("a.hs", "a = 1\n{-\n  explanation -- text\n-}\nb = 2\n"),
    ("a.hs", "a = 1\n{- outer {- inner -} still -}\nb = 2\n"),
])
def test_lua_and_haskell_block_comments_are_removed_whole(name, source):
    assert strip(name, source) == "a = 1\nb = 2\n"


def test_sql_comments_are_still_removed():
    assert strip("a.sql", "select 1 -- a\n/* b */\nfrom t\n") == "select 1 \nfrom t\n"


@pytest.mark.parametrize("name", ["a.swift", "a.kt", "a.kts", "a.scala", "a.dart"])
def test_nested_block_comments_are_removed_whole(name):
    assert strip(name, "a\n/* outer /* inner */ still */\nb\n") == "a\nb\n"


def test_java_block_comments_do_not_nest():
    assert strip("a.java", "/* a /* b */\nint x;\n") == "int x;\n"


@pytest.mark.parametrize("code", [
    'const r = x! / 2 + y.split("/").length;\nconst u = "http://a";\n',
    'const r = o.in / 2 + p("/");\nconst u = "http://a";\n',
    "if (a) /[/*]/.test(s)\nkeep()\n",
    "export default /\\/*/\nkeep()\n",
    'const of = 2;\nconst n = of / f("/)");\nconst u = "http://a";\n',
    "for (const x of /\\/\\//.exec(s)) keep()\n",
    "for await (const [a, b] of /\\/\\//g.exec(s)) keep()\n",
    "for (a.b of /\\/\\//.exec(s)) keep()\n",
    "for (a[0] of /\\/\\//.exec(s)) keep()\n",
    'for (let i = of / f("/)"); i; i--) keep()\nconst u = "http://a";\n',
])
def test_javascript_code_around_slashes_survives(code):
    assert strip("a.ts", code) == code


def test_jsx_expressions_split_by_a_slash_do_not_hide_a_comment():
    source = "<p>{a}/{b} {/* don't */}</p>\nconst u = 'http://a';\n"
    assert strip("a.tsx", source) == "<p>{a}/{b} {}</p>\nconst u = 'http://a';\n"


def test_haskell_pragmas_are_kept():
    code = "{-# LANGUAGE OverloadedStrings #-}\nmain = pure ()\n"
    assert strip("a.hs", code) == code


@pytest.mark.parametrize("name", ["a.kt", "a.scala", "a.swift", "a.dart"])
def test_triple_quoted_strings_are_not_scanned_for_comments(name):
    code = 'val a = """5" /* """\nfun keep() {}\n'
    assert strip(name, code) == code


@pytest.mark.parametrize("code", [
    "echo \\ #x\n",
    "y=${x:-a #b}\n",
    "cat <<EOF\nit's #1 # here\nEOF\nls\n",
    "cat <<-'END'\n\ta # b\n\tEND\n",
])
def test_shell_text_that_only_looks_like_a_comment_survives(code):
    assert strip("a.sh", code) == code


def test_shell_comment_after_a_heredoc_is_removed():
    assert strip("a.sh", "cat <<EOF\nx\nEOF\nls # c\nn=$((1<<k)) # d\n") == "cat <<EOF\nx\nEOF\nls \nn=$((1<<k)) \n"


def test_shell_comment_on_a_heredoc_header_is_removed():
    assert strip("a.sh", "cat <<EOF # note\nbody # keep\nEOF\n") == "cat <<EOF \nbody # keep\nEOF\n"


@pytest.mark.parametrize("source, expected", [
    ("printf '%s\\n' '${' # note\n", "printf '%s\\n' '${' \n"),
    ("echo \\${ # note\n", "echo \\${ \n"),
    ("echo ${a:-${b}} # note\n", "echo ${a:-${b}} \n"),
])
def test_shell_comment_after_a_quoted_or_closed_expansion_is_removed(source, expected):
    assert strip("a.sh", source) == expected


def test_shell_comment_inside_a_nested_expansion_survives():
    code = "echo ${a:-${b} #c}\n"
    assert strip("a.sh", code) == code


def test_yaml_backslash_does_not_escape_the_space_before_a_comment():
    assert strip("a.yaml", "path: foo\\ # note\n") == "path: foo\\ \n"


@pytest.mark.parametrize("name", ["a.dart", "a.swift"])
def test_escaped_quotes_do_not_close_a_triple_quoted_string(name):
    code = 'var s = """a \\""" // literal\nend""";\n'
    assert strip(name, code) == code


@pytest.mark.parametrize("hashes", ["#", "##"])
def test_swift_extended_delimiter_string_ignores_backslashes(hashes):
    code = f'let a = {hashes}"""\nx\\"""{hashes}\nlet b = """\nhttp://x\n"""\n'
    assert strip("a.swift", code) == code


def test_dart_raw_triple_quoted_string_ignores_backslashes():
    assert strip("a.dart", "var s = r'''a \\''' // c\n") == "var s = r'''a \\''' \n"


def test_kotlin_triple_quoted_string_ignores_backslashes():
    assert strip("a.kt", 'val s = """a \\""" // c\n') == 'val s = """a \\""" \n'


@pytest.mark.parametrize("code", [
    "echo 'don'\\''t # x'\n",
    "echo \\\" '# x'\n",
    "echo 'a\\' ; echo ' # x'\n",
    "echo $'a\\' # x'\n",
    "cat <<EOF\n\tEOF\n# body\nEOF\n",
])
def test_shell_quoting_does_not_turn_text_into_a_comment(code):
    assert strip("a.sh", code) == code


@pytest.mark.parametrize("code", [
    "local q = [[ select 1 -- text ]]\n",
    "local s = [[ --[[ x ]]\nkeep()\n",
    "local s = [==[ ]] -- text ]==]\n",
])
def test_lua_long_strings_are_kept(code):
    assert strip("a.lua", code) == code
