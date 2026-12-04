import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from stripper import get_syntax, literals, strip_source


def strip(name, source):
    return strip_source(source, get_syntax(Path(name)))


def run_in_place(*paths):
    cmd = [sys.executable, str(SCRIPTS / "strip_comments.py"), "-i", *map(str, paths)]
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def test_in_place_reports_and_rewrites_only_changed_files(tmp_path):
    (tmp_path / "clean.c").write_bytes(b"int x;\r\n")
    (tmp_path / "noisy.c").write_text("int y; // gone\n")
    result = run_in_place(tmp_path)
    assert result.stdout.splitlines() == [f"Stripped: {tmp_path / 'noisy.c'}"]
    assert (tmp_path / "clean.c").read_bytes() == b"int x;\r\n"
    assert (tmp_path / "noisy.c").read_text() == "int y; \n"


def test_failed_temp_write_leaves_no_temp_file(tmp_path, monkeypatch):
    import strip_comments

    target = tmp_path / "a.c"
    target.write_text("int x;\n")

    real_fdopen = os.fdopen

    class FullDisk:
        def __init__(self, fd, mode):
            self.file = real_fdopen(fd, mode)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.file.close()

        def write(self, data):
            raise OSError("disk full")

    monkeypatch.setattr(os, "fdopen", FullDisk)
    with pytest.raises(OSError, match="disk full"):
        strip_comments._write_atomically(target, "int y;\n")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.c"]
    assert target.read_text() == "int x;\n"


def test_in_place_exits_non_zero_when_a_file_cannot_be_read(tmp_path):
    (tmp_path / "bad.c").write_bytes(b"int x; // \xff\n")
    (tmp_path / "good.c").write_text("int y; // gone\n")
    result = run_in_place(tmp_path)
    assert result.returncode == 1
    assert (tmp_path / "good.c").read_text() == "int y; \n"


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


@pytest.mark.parametrize("source, expected", [
    ("s = foldl' f z xs -- sum\nt = 1 -- one\n", "s = foldl' f z xs \nt = 1 \n"),
    ("go'' n = n {- x -}\nc = 'a' -- char\n", "go'' n = n \nc = 'a' \n"),
    ("return' x = x -- remove\n", "return' x = x \n"),
    ("f = do' -- 'x'\n", "f = do' \n"),
])
def test_haskell_primes_do_not_open_a_char_literal(source, expected):
    assert strip("a.hs", source) == expected


def test_a_java_text_block_keeps_its_slashes_and_quotes():
    code = 'String s = """\n    {"u": "http://x"} \\""" // in\n    """; // gone\n'
    assert strip("a.java", code) == 'String s = """\n    {"u": "http://x"} \\""" // in\n    """; \n'


@pytest.mark.parametrize("name, source, expected", [
    ("a.rb", "s = <<~SH # c\n  # keep\nSH\nx = 1 # gone\n", "s = <<~SH \n  # keep\nSH\nx = 1 \n"),
    ("a.rb", "s = <<-'EOS'\n# keep\n  EOS\n", "s = <<-'EOS'\n# keep\n  EOS\n"),
    ("a.rb", "a = b <<c # gone\n", "a = b <<c \n"),
    ("a.rb", "arr<<x # gone\nx\n", "arr<<x \nx\n"),
    ("a.pl", "print OUT<<EOT;\n#ifndef H\nEOT\n", "print OUT<<EOT;\n#ifndef H\nEOT\n"),
    ("a.pl", 'print <<"EOF";\n# keep\nEOF\nmy $x; # gone\n', 'print <<"EOF";\n# keep\nEOF\nmy $x; \n'),
    ("a.pl", "print <<~EOF;\n  # keep\n  EOF\n", "print <<~EOF;\n  # keep\n  EOF\n"),
    ("a.pl", "my $s = << 'EOF';\n# literal\nEOF\n", "my $s = << 'EOF';\n# literal\nEOF\n"),
    ("a.pl", 'print << "EOF"; # gone\n# keep\nEOF\n', 'print << "EOF"; \n# keep\nEOF\n'),
    ("a.pl", "print << EOF; # gone\n# gone\nEOF\n", "print << EOF; \nEOF\n"),
    ("a.rb", "a = b << 'EOF' # gone\n# gone\nEOF\n", "a = b << 'EOF' \nEOF\n"),
])
def test_ruby_and_perl_heredoc_bodies_are_kept(name, source, expected):
    assert strip(name, source) == expected


@pytest.mark.parametrize("name, source, expected", [
    ("a.rb", "puts(<<ONE, <<TWO)\nfirst\nONE\n# literal\nTWO\n", "puts(<<ONE, <<TWO)\nfirst\nONE\n# literal\nTWO\n"),
    (
        "a.rb",
        "puts(<<ONE, <<~TWO) # gone\n# a\nONE\n  # b\n  TWO\nx # gone\n",
        "puts(<<ONE, <<~TWO) \n# a\nONE\n  # b\n  TWO\nx \n",
    ),
    ("a.pl", 'print <<A, << "B";\n# a\nA\n# b\nB\n', 'print <<A, << "B";\n# a\nA\n# b\nB\n'),
    ("a.sh", "cat <<A <<-'B' # gone\n# a\nA\n\t# b\n\tB\n", "cat <<A <<-'B' \n# a\nA\n\t# b\n\tB\n"),
])
def test_every_heredoc_opened_on_one_line_keeps_its_body(name, source, expected):
    assert strip(name, source) == expected


@pytest.mark.parametrize("name, first, second", [
    ("a.rb", "a = <<~SQL # like <<EOS\n  select 1\nSQL\n", "b = <<DOC\n"),
    ("a.rb", 'a = <<~SQL + "<<EOS"\n  select 1\nSQL\n', "b = <<DOC\n"),
    ("a.sh", "cat <<SQL # like <<EOS\nselect 1\nSQL\n", "cat <<DOC\n"),
    ("a.sh", "cat <<SQL 'a <<EOS b'\nselect 1\nSQL\n", "cat <<DOC\n"),
    ("a.pl", "print <<SQL; # like <<EOS\nselect 1\nSQL\n", "print <<DOC;\n"),
    ("a.pl", 'print <<SQL, "<<EOS";\nselect 1\nSQL\n', "print <<DOC;\n"),
])
def test_a_heredoc_opener_in_a_header_comment_or_string_opens_no_body(name, first, second):
    body = "EOS\n# literal in doc\nDOC\n"
    assert strip(name, first + second + body) == strip(name, first) + second + body


def test_code_after_a_heredoc_with_an_opener_in_its_header_comment_is_stripped():
    source = "a = <<~SQL # like <<EOS\n  select 1\nSQL\nb = 2 # gone\nc = <<EOS\nx\nEOS\n"
    assert strip("a.rb", source) == "a = <<~SQL \n  select 1\nSQL\nb = 2 \nc = <<EOS\nx\nEOS\n"


@pytest.mark.parametrize("operand", ["$x", "$a[0]", "f(1)", "2", "$::x", "$x::y", "return $x", "print STDOUT $x"])
@pytest.mark.parametrize("shift", ["<< 'B'", '<< "B"', "<<B"])
def test_perl_shift_after_a_term_opens_no_heredoc(operand, shift):
    source = f"my $y = {operand} {shift}; # gone\nmy $z = 1; # also gone\nB\n"
    assert strip("a.pl", source) == f"my $y = {operand} {shift}; \nmy $z = 1; \nB\n"


@pytest.mark.parametrize("header", [
    'print << "B";\n',
    "print STDERR <<B;\n",
    "print $fh <<B;\n",
    '$n++ or print $err <<"B";\n',
    'say $fh <<"B";\n',
    "system $x <<B;\n",
    "exec $x <<'B';\n",
    "my @s = sort $by <<B;\n",
    "my $o = new $class <<B;\n",
])
def test_perl_heredoc_after_print_or_an_indirect_object_keeps_its_body(header):
    source = header + "# kept\nB\n"
    assert strip("a.pl", source) == source


def test_perl_blank_before_a_quoted_delimiter_after_a_filehandle_is_a_shift():
    source = 'print $fh << "B"; # gone\n# gone too\nB\n'
    assert strip("a.pl", source) == 'print $fh << "B"; \nB\n'


@pytest.mark.parametrize("name, literal", [
    ("a.rb", "%q(a <<B # kept)"),
    ("a.rb", "%w[<<B #kept]"),
    ("a.rb", "%Q{<<B # kept}"),
    ("a.pl", "q(a <<B # kept)"),
    ("a.pl", "qq{<<B # kept}"),
    ("a.pl", "qw(<<B #kept)"),
])
def test_quote_like_literals_keep_their_text_and_open_no_heredoc(name, literal):
    source = f"x = {literal};\n# gone\nB\n"
    assert strip(name, source) == f"x = {literal};\nB\n"


def test_a_scan_keeps_no_terminator_index():
    strip("a.rb", "a = <<~A\n  x\nA\nb = <<B\ny\nB\n")
    assert literals._terminator_ends.cache_info().currsize == 0
    assert literals._last_index.cache_info().currsize == 0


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


def test_a_missing_path_exits_2_and_touches_no_file(tmp_path):
    (tmp_path / "a.c").write_text("int x; // kept\n")
    result = run_in_place(tmp_path, tmp_path / "missing")
    assert result.returncode == 2
    assert "path not found" in result.stderr
    assert (tmp_path / "a.c").read_text() == "int x; // kept\n"


def test_no_path_is_a_usage_error():
    assert run_in_place().returncode == 2


def test_in_place_keeps_the_file_mode(tmp_path):
    path = tmp_path / "run.sh"
    path.write_text("echo hi # gone\n")
    path.chmod(0o755)
    run_in_place(path)
    assert path.stat().st_mode & 0o777 == 0o755
    assert [p.name for p in tmp_path.iterdir()] == ["run.sh"]


def test_in_place_through_a_symlink_strips_the_target_and_keeps_the_link(tmp_path):
    target = tmp_path / "real.c"
    target.write_text("int y; // gone\n")
    link = tmp_path / "link.c"
    link.symlink_to(target)
    run_in_place(link)
    assert link.is_symlink()
    assert target.read_text() == "int y; \n"


def test_a_form_feed_in_a_comment_keeps_later_blank_lines():
    assert strip("a.c", "int a; // x\fy\n\nint b; // c\n") == "int a; \n\nint b; \n"


def test_in_place_keeps_crlf_line_endings(tmp_path):
    path = tmp_path / "a.c"
    path.write_bytes(b"int x; // a\r\nint y;\r\n/* b\r\n c */\r\nint z;\r\n")
    run_in_place(path)
    assert path.read_bytes() == b"int x; \r\nint y;\r\nint z;\r\n"


@pytest.mark.parametrize("source, expected", [
    ("run: |  # gone\n  # kept\n  echo hi\nnext: 1 # gone\n", "run: |  \n  # kept\n  echo hi\nnext: 1 \n"),
    ("steps:\n  - run: >-\n      # kept\n\n      make\n  # gone\n  - name: x\n",
     "steps:\n  - run: >-\n      # kept\n\n      make\n  - name: x\n"),
    ("- |\n  # kept\n# gone\n", "- |\n  # kept\n"),
])
def test_yaml_block_scalar_lines_are_content(source, expected):
    assert strip("a.yml", source) == expected


def _strip_seconds(source):
    start = time.perf_counter()
    assert strip("a.yml", source) == source
    return time.perf_counter() - start


@pytest.mark.parametrize("count", [3, 5_000])
@pytest.mark.parametrize("indicator", ["|", ">"])
def test_yaml_line_of_owned_block_headers_strips_only_its_trailing_comment(indicator, count):
    line = "key: " + f"a - {indicator} " * count
    body = "  body # kept\nnext: 1"
    assert strip("a.yml", f"{line}# gone\n{body} # gone\n") == f"{line}\n{body} \n"
    assert strip("a.yml", f"{line}\n{body}\n") == f"{line}\n{body}\n"


@pytest.mark.parametrize("unit", ["a | ", "a > ", "a - | ", "a - > "])
def test_yaml_long_line_of_block_indicators_strips_in_linear_time(unit):
    size = 60_000
    plain = _strip_seconds("key: " + "x" * size + "\n")
    indicators = _strip_seconds("key: " + unit * (size // len(unit)) + "\n")
    assert indicators < 8 * plain + 0.5


def _seconds(name, source):
    start = time.perf_counter()
    assert strip(name, source) == source
    return time.perf_counter() - start


@pytest.mark.parametrize("name, line", [
    ("a.pl", "print << 'EOF';\n"),
    ("a.pl", "print <<'EOF';\n"),
    ("a.rb", "x(<<A, <<B)\nA\n"),
    ("a.sh", "x <<A <<B\nA\n"),
    ("a.pl", "x(<<A, <<B);\nA\n"),
])
def test_unterminated_heredocs_strip_in_linear_time(name, line):
    lines = 12_000
    plain = _seconds(name, "".join("z" * len(part) + "\n" for part in line.splitlines()) * lines)
    openers = _seconds(name, line * lines)
    assert openers < 4 * plain + 0.5


@pytest.mark.parametrize("name, line", [("a.pl", "$x = q{a\n"), ("a.pl", "@x = qw[a\n"), ("a.rb", "x = %w[a\n")])
def test_unterminated_quote_like_literals_strip_in_linear_time(name, line):
    lines = 8_000
    plain = _seconds(name, ("z" * (len(line) - 1) + "\n") * lines)
    openers = _seconds(name, line * lines)
    assert openers < 4 * plain + 0.5


@pytest.mark.parametrize("name, opener", [("a.sh", "x <<-Q\n"), ("a.rb", "x <<~Q\n")])
def test_many_two_opener_lines_keep_unterminated_heredocs_linear(name, opener):
    block = opener + "".join(f"cat <<A <<B{k}\nA\nB{k}\n" for k in range(16))
    plain = _seconds(name, "".join("z" * len(part) + "\n" for part in block.splitlines()) * 500)
    openers = _seconds(name, block * 500)
    assert openers < 4 * plain + 0.5


def test_yaml_apostrophe_inside_a_plain_scalar_opens_no_string():
    source = "key: don't # gone\nother: 'a # kept'\n"
    assert strip("a.yml", source) == "key: don't \nother: 'a # kept'\n"


def test_jsx_apostrophe_in_text_opens_no_string():
    source = "const a = <p>Don't</p>;\nconst u = 'http://x';\n"
    assert strip("a.tsx", source) == source


def test_minified_string_after_a_keyword_is_still_a_string():
    source = "function f(x){if(x)return'a//b';throw'c//d'}\n"
    assert strip("a.js", source) == source


@pytest.mark.parametrize("name, source, expected", [
    ("a.pl", "=head1 NAME\n\nit's and/or 'x\n\n=cut\n\nmy $x = 1; # gone\n", "\n\n\nmy $x = 1; \n"),
    ("a.pl", "my $x = 1; # gone\n__END__\n# data, not code\n", "my $x = 1; \n__END__\n# data, not code\n"),
    ("a.pl", "1;\n__END__\n=head1 NAME\n\n  # example\n=cut\nraw\n", "1;\n__END__\n\nraw\n"),
    ("a.pl", "$x =~ m,/$,;\n# gone\nmy $y = $'; # gone\n", "$x =~ m,/$,;\nmy $y = $'; \n"),
    ("a.pl", "for (@p) { s,/$,, }    # gone\n# gone\nmy $z = 1;\n", "for (@p) { s,/$,, }    \nmy $z = 1;\n"),
    ("a.rb", "=begin\nit's\n=end\nx = 1 # gone\n", "x = 1 \n"),
    ("a.rb", "x = 1 # gone\n__END__\n# data\n", "x = 1 \n__END__\n# data\n"),
    ("a.rb", "puts 1\n__END__\n# keep\n=begin\ndata\n=end\n", "puts 1\n__END__\n# keep\n=begin\ndata\n=end\n"),
])
def test_perl_and_ruby_doc_blocks_go_and_data_sections_stay(name, source, expected):
    assert strip(name, source) == expected


@pytest.mark.parametrize("name, source, expected", [
    ("a.pl", "$s =~ s/#//g; # gone\n", "$s =~ s/#//g; \n"),
    ("a.pl", "my $r = qr{#}; # gone\n", "my $r = qr{#}; \n"),
    ("a.pl", "$s =~ tr{#}{x}; # gone\n", "$s =~ tr{#}{x}; \n"),
    ("a.pl", "my @p = split /#/, $line;\n", "my @p = split /#/, $line;\n"),
    ("a.pl", "my %h = (y => 1); # gone\n", "my %h = (y => 1); \n"),
    ("a.rb", "x = y =~ /a#b/ # gone\n", "x = y =~ /a#b/ \n"),
    ("a.rb", "r = %r{#x} # gone\n", "r = %r{#x} \n"),
    ("a.rb", "half = a / 2 # gone\nd = e / f\n", "half = a / 2 \nd = e / f\n"),
])
def test_hash_inside_a_perl_or_ruby_regex_is_code(name, source, expected):
    assert strip(name, source) == expected


@pytest.mark.parametrize("name", ["Dockerfile", "app.dockerfile"])
def test_dockerfile_comments_only_start_a_line(name):
    source = "# syntax=docker/dockerfile:1\n# gone\nENV X=a#b\n  # gone\nRUN echo don't # kept\n"
    assert strip(name, source) == "# syntax=docker/dockerfile:1\nENV X=a#b\nRUN echo don't # kept\n"


@pytest.mark.parametrize("name, source, expected", [
    ("a.cs", 'var p = @"C:\\"; // gone\n', 'var p = @"C:\\"; \n'),
    ("a.cs", 'var q = @"say ""hi"" // kept"; // gone\n', 'var q = @"say ""hi"" // kept"; \n'),
    ("a.cs", 'var r = """\n\\""" // gone\n', 'var r = """\n\\""" \n'),
    ("a.go", "p := `C:\\` // gone\n", "p := `C:\\` \n"),
    ("a.sql", "SELECT 'C:\\' -- gone\n", "SELECT 'C:\\' \n"),
    ("a.sql", "SELECT E'it\\'s -- kept' -- gone\n", "SELECT E'it\\'s -- kept' \n"),
])
def test_backslash_escapes_only_where_the_language_has_them(name, source, expected):
    assert strip(name, source) == expected
