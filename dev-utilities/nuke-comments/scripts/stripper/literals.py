"""Recognisers for what code holds at one position: comment openers, quotes, and literals kept verbatim.

Each recogniser reads ``source`` at ``i`` and never mutates. ``out`` is the chunk list emitted so far, and the
regex recognisers look back over a fixed number of its chunks.
"""

import re
from bisect import bisect_left
from collections.abc import Callable, Container, Iterable, Iterator, Sequence
from dataclasses import dataclass
from functools import lru_cache
from itertools import chain

from .syntax import RegexLiteral, ScriptDocs, Syntax, Verbatim


@dataclass(frozen=True)
class Span:
    """Emits ``text``, then ``rescan`` with its comments removed, then ``after``."""

    consumed: int
    text: str
    rescan: str = ""
    after: str = ""


CodeStarts = Callable[[str], Container[int]]

_LUA_LONG_COMMENT = re.compile(r"--\[(=*)\[")
# Without the trailing lookahead, two divisions on a line read as one regex and hide what follows.
_REGEX_LITERAL = re.compile(
    r"/(?![/*>])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/[dgimsuvy]*"
    r"(?=[ \t]*(?:[).,;:\]}|&?=!+\r\n<>-]|(?:in|instanceof|as)\b|$)|[ \t]+/[/*])"
)
# `<` is absent so that a JSX closing tag is never read as the start of a regex.
_BEFORE_REGEX = re.compile(
    r"(?:^|[(,=:\[&|?{};}*%>~^]|(?<![\w)\]])!|(?<!\+)\+|(?<!-)-"
    r"|(?<![.\w$])(?:return|typeof|case|delete|void|throw|new|in|instanceof|yield|await|else|do|default)"
    # `of` is also a plain identifier, so it precedes a regex only as the `for...of` separator.
    r"|\bfor\s*(?:await\s*)?\(\s*(?:(?:const|let|var)\s+)?(?:[\[{][^()]*[\]}]|[^()=;]+?)\s+of"
    r"|\b(?:if|while)\s*\((?:[^()]|\([^()]*\))*\))$"
)
_TRIPLE_DOUBLE = re.compile(r'"""[\s\S]*?"""+')
_TRIPLE_DOUBLE_ESCAPED = re.compile(r'"""(?:\\[\s\S]|[^\\])*?"""+')
_TRIPLE_EITHER_ESCAPED = re.compile(r'"""(?:\\[\s\S]|[^\\])*?"""+|' + r"'''(?:\\[\s\S]|[^\\])*?'''")
_TRIPLE_EITHER = re.compile(r'"""[\s\S]*?"""+|' + r"'''[\s\S]*?'''")
_SHELL_HEREDOC = re.compile(r"""(?<!<)<<(?!<)(-)?[ \t]*\\?(['"]?)([A-Za-z_]\w*)\2(?=[\s;&|<>()])""")


def _script_heredoc(gap: str) -> re.Pattern[str]:
    # Right after a word, `arr<<x` is a shift and only an all-caps terminator, as in `print OUT<<EOT`, opens one.
    return re.compile(
        rf"""(?:(?<![<\w)\]])|(?<=\w)(?=<<[-~]?{gap}['"`]?[A-Z_][A-Z0-9_]*['"`]?(?!\w)))"""
        rf"""<<([-~])?{gap}(['"`]?)([A-Za-z_]\w*)\2(?!\w)"""
    )


_PERL_SHIFT_OPERAND = re.compile(r"(?:(?<![\w$@%])\$(?:\w|::)+|(?<![\w.])\d[\w.]*|[)\]])[ \t]*\Z")
# A call such as `print $fh <<EOF` or `system $cmd <<EOF` takes the scalar as its indirect object.
_PERL_INDIRECT_OBJECT = re.compile(
    r"(?<![\w$@%&>:-])(?!(?:return|and|or|not|xor|x|lt|gt|le|ge|eq|ne|cmp|if|unless|while|until)\b|[A-Z_\d]+\b)"
    r"[A-Za-z_]\w*[ \t]+\$\w+[ \t]*\Z"
)


def _never(_before: str, _opener: str) -> bool:
    return False


def _perl_shift(before: str, opener: str) -> bool:
    indirect = _PERL_INDIRECT_OBJECT.search(before) and not opener.startswith(("<< ", "<<\t"))
    return bool(_PERL_SHIFT_OPERAND.search(before)) and not indirect


@dataclass(frozen=True)
class _HeredocKind:
    opener: re.Pattern[str]
    indent: str
    is_shift: Callable[[str, str], bool] = _never


# Under `<<-` a shell terminator may follow tabs only; Ruby and Perl `<<~` and Ruby `<<-` allow any indent.
# Perl alone allows blanks before a quoted terminator, as in `<< "EOF"`.
_HEREDOCS = {
    Verbatim.HEREDOC: _HeredocKind(_SHELL_HEREDOC, "\t"),
    Verbatim.SCRIPT_HEREDOC: _HeredocKind(_script_heredoc(""), " \t"),
    Verbatim.PERL_HEREDOC: _HeredocKind(_script_heredoc(r"""(?:[ \t]+(?=['"`]))?"""), " \t", _perl_shift),
}
_LINE = re.compile(r"[^\n]*\n|[^\n]+")
_LUA_LONG_STRING = re.compile(r"\[(=*)\[[\s\S]*?\]\1\]")
_EXPANSION_TOKENS = re.compile(r"\\.|'[^']*'|\$\{|\}")
_CSHARP_VERBATIM = re.compile(r'"(?:[^"]|"")*"')
_YAML_BLOCK_HEADER = re.compile(r"[|>][1-9+-]{0,2}(?=[ \t]|\r?\n|$)")
_YAML_INDENT = re.compile(r"[ \t]*(?:-[ \t]+)*")
_PAIRS = {"(": ")", "[": "]", "{": "}", "<": ">"}
_PERL_QUOTE_LIKE = re.compile(r"(?<![\w$@%&>-])(s|tr|y|m|qr|qq|qw|qx|q)(?=[^\w\s)\]}>,;=])")
_PERL_BOUND_QUOTE_LIKE = re.compile(r"(s|tr|y|m|qr)(?=[^\w\s])")
_RUBY_PERCENT_LITERAL = re.compile(r"(?<![\w)\]])%[qQwWiIsxr](?=[^\w\s])")
_BEFORE_SCRIPT_REGEX = re.compile(
    r"(?:^|[(,=~!\[{;|&?:]|\b(?:split|grep|map|if|unless|when|and|or|not|return|until|while))$"
)
_REGEX_FLAGS = re.compile(r"[a-z]*")
_KEYWORD_BEFORE_STRING = re.compile(
    r"(?<![.\w$])(?:return|typeof|case|throw|in|of|yield|await|else|do|void|delete|new|default)$"
)
_WORD_CHAR = re.compile(r"[\w$]")
_WORD_THEN_PRIMES = re.compile(r"[\w$]'*\Z")
_NOT_LINE_BREAK = re.compile(r"[^\r\n]")


def _tail(out: Sequence[str], chunks: int) -> str:
    return "".join(out[-chunks:]).rstrip()


def _line_before(source: str, i: int) -> str:
    return source[source.rfind("\n", 0, i) + 1 : i]


def _recent(source: str, j: int) -> str:
    lo = max(0, j - 128)
    return source[source.rfind("\n", lo, j) + 1 or lo : j]


def _line_end(source: str, j: int) -> int:
    eol = source.find("\n", j)
    return len(source) if eol == -1 else eol + 1


def _whole(found: re.Match[str] | None) -> Span | None:
    return Span(len(found.group(0)), found.group(0)) if found else None


def block_opener(source: str, i: int, syntax: Syntax) -> tuple[str, str] | None:
    """Return the opener and closer of the block comment starting at ``i``, or None."""
    if syntax.long_bracket:
        found = _LUA_LONG_COMMENT.match(source, i)
        return (found.group(0), f"]{found.group(1)}]") if found else None
    # The compiler reads Haskell pragmas, so removing one changes the program.
    if source.startswith("{-#", i):
        return None
    return next((pair for pair in syntax.block if source.startswith(pair[0], i)), None)


def _inside_word(source: str, i: int, syntax: Syntax) -> bool:
    if syntax.comment_after is None or i == 0:
        return False
    escaped = syntax.backslash_escapes and i > 1 and source[i - 2] == "\\"
    return source[i - 1] not in syntax.comment_after or escaped


def _expansion_depth(text: str) -> int:
    depth = 0
    for token in (m.group(0) for m in _EXPANSION_TOKENS.finditer(text)):
        depth = depth + 1 if token == "${" else max(depth - 1, 0) if token == "}" else depth
    return depth


def _inside_expansion(source: str, i: int, syntax: Syntax) -> bool:
    return syntax.parameter_expansion and _expansion_depth(_line_before(source, i)) > 0


def _after_sigil(source: str, i: int, syntax: Syntax) -> bool:
    return syntax.last_index_sigil and source[i - 1 : i] == "$"


def _after_line_start(source: str, i: int, syntax: Syntax) -> bool:
    return syntax.line_start_only and _line_before(source, i).strip() != ""


def line_opener(source: str, i: int, syntax: Syntax) -> str | None:
    """Return the line-comment delimiter starting at ``i``, or None when there is none or it is part of code."""
    found = next((d for d in syntax.line if source.startswith(d, i)), None)
    if found is None:
        return None
    inside_code = (
        _inside_word(source, i, syntax)
        or _inside_expansion(source, i, syntax)
        or _after_sigil(source, i, syntax)
        or _after_line_start(source, i, syntax)
    )
    return None if inside_code else found


def _word_apostrophe(source: str, i: int, syntax: Syntax) -> bool:
    if not syntax.apostrophe_in_words or source[i] != "'":
        return False
    if not _WORD_THEN_PRIMES.search(source, max(i - 64, 0), i):
        return False
    return not (syntax.keyword_opens_quote and _KEYWORD_BEFORE_STRING.search(source, max(i - 16, 0), i))


def quote_opens(source: str, i: int, syntax: Syntax) -> bool:
    """Whether the quote at ``i`` starts a string rather than being plain text."""
    if source[i] not in syntax.quotes or _word_apostrophe(source, i, syntax) or _after_sigil(source, i, syntax):
        return False
    before = _line_before(source, i).rstrip(" \t")
    return syntax.quote_after is None or not before or before[-1] in syntax.quote_after


def single_quote_escapes(source: str, i: int, syntax: Syntax) -> bool:
    """Whether a backslash escapes inside the single-quoted string opening at ``i``."""
    prefix = source[i - 1 : i]
    if syntax.backslash_escapes:
        return prefix == "$"
    if syntax.escape_prefix is not None:
        return prefix != "" and prefix in syntax.escape_prefix
    return True


def _is_raw_prefix(source: str, i: int) -> bool:
    return i > 0 and source[i - 1] == "r" and (i == 1 or not _WORD_CHAR.match(source[i - 2]))


def _dart_string(source: str, i: int) -> re.Match[str] | None:
    return (_TRIPLE_EITHER if _is_raw_prefix(source, i) else _TRIPLE_EITHER_ESCAPED).match(source, i)


def _swift_string(source: str, i: int) -> re.Match[str] | None:
    if not source.startswith('"""', i):
        return None
    hashes = len(source[:i]) - len(source[:i].rstrip("#"))
    if not hashes:
        return _TRIPLE_DOUBLE_ESCAPED.match(source, i)
    # In `#"""` strings a backslash escapes nothing, and only `"""` plus the same `#` run closes them.
    return re.compile(r'"""[\s\S]*?"""' + "#" * hashes).match(source, i)


def _csharp_string(source: str, i: int) -> re.Match[str] | None:
    if source.startswith('"""', i):
        return _TRIPLE_DOUBLE.match(source, i)
    if source[i] == '"' and "@" in source[max(i - 2, 0) : i]:
        return _CSHARP_VERBATIM.match(source, i)
    return None


_MATCHED_STRINGS: dict[Verbatim, Callable[[str, int], re.Match[str] | None]] = {
    Verbatim.TRIPLE_DOUBLE: _TRIPLE_DOUBLE.match,
    Verbatim.TEXT_BLOCK: _TRIPLE_DOUBLE_ESCAPED.match,
    Verbatim.DART: _dart_string,
    Verbatim.SWIFT: _swift_string,
    Verbatim.CSHARP: _csharp_string,
}


def _yaml_block_end(source: str, j: int, owner_indent: int) -> int:
    while j < len(source):
        line = source[j : _line_end(source, j)]
        if line.strip() and len(line) - len(line.lstrip(" ")) <= owner_indent:
            return j
        j += len(line)
    return j


def _space_start(source: str, i: int) -> int:
    k = i
    while k and source[k - 1] != "\n" and source[k - 1].isspace():
        k -= 1
    return k


def _owns_block(source: str, i: int) -> bool:
    k = _space_start(source, i)
    mark = source[k - 1] if k else "\n"
    return mark == ":" or (mark in "-?" and (k < 2 or source[k - 2] in " \t\n"))


def _yaml_block(source: str, i: int) -> Span | None:
    header = _YAML_BLOCK_HEADER.match(source, i)
    if not header or not _owns_block(source, i):
        return None
    before = _line_before(source, i).rstrip()
    owner_indent = min(len(_YAML_INDENT.match(before).group(0)), len(before) - 1)
    eol = _line_end(source, header.end())
    end = _yaml_block_end(source, eol, owner_indent)
    # Only the header tail is scanned for comments; the block body is emitted verbatim.
    return Span(end - i, source[i : header.end()], source[header.end() : eol], source[eol:end])


def _line_text(line: str) -> str:
    return line.removesuffix("\n").removesuffix("\r") if line.endswith("\n") else line


@lru_cache(maxsize=2)
def _terminator_ends(source: str, indent: str) -> dict[str, list[int]]:
    ends: dict[str, list[int]] = {}
    for line in _LINE.finditer(source):
        text = _line_text(line.group(0))
        ends.setdefault(text.lstrip(indent), []).append(line.start() + len(text))
    return ends


def _body_end(source: str, j: int, opener: re.Match[str], kind: _HeredocKind) -> int | None:
    ends = _terminator_ends(source, kind.indent if opener.group(1) else "").get(opener.group(3), [])
    k = bisect_left(ends, j)
    return ends[k] if k < len(ends) else None


def _bodies_end(source: str, eol: int, openers: Iterable[re.Match[str]], kind: _HeredocKind) -> int | None:
    end = None
    for opener in openers:
        found = _body_end(source, eol if end is None else _line_end(source, end), opener, kind)
        if found is None:
            return end
        end = found
    return end


def _code_openers(source: str, start: int, eol: int, kind: _HeredocKind, code: CodeStarts) -> Iterator[re.Match[str]]:
    candidates = list(kind.opener.finditer(source, start, eol))
    starts = code(source[start:eol]) if candidates else frozenset()
    yield from (opener for opener in candidates if opener.start() - start in starts and _opens(source, opener, kind))


def _opens(source: str, opener: re.Match[str], kind: _HeredocKind) -> bool:
    return not kind.is_shift(_recent(source, opener.start()), opener.group(0))


def forget_terminators() -> None:
    """Drop the terminator index and closer positions kept for the last scanned source."""
    _terminator_ends.cache_clear()
    _last_index.cache_clear()


def _heredoc(source: str, i: int, kind: _HeredocKind, code: CodeStarts) -> Span | None:
    first = kind.opener.match(source, i)
    eol = _line_end(source, first.end()) if first and _opens(source, first, kind) else len(source)
    if eol >= len(source):
        return None
    end = _bodies_end(source, eol, chain([first], _code_openers(source, first.end(), eol, kind, code)), kind)
    if end is None:
        return None
    # The rest of the header line is ordinary code, so a comment there is removed; each body is kept.
    return Span(end - i, source[i : first.end()], source[first.end() : eol], source[eol:end])


def _verbatim(source: str, i: int, kind: Verbatim, code: CodeStarts) -> Span | None:
    if kind in _HEREDOCS:
        return _heredoc(source, i, _HEREDOCS[kind], code)
    if kind is Verbatim.YAML_BLOCK:
        return _yaml_block(source, i)
    return _whole(_MATCHED_STRINGS[kind](source, i))


@lru_cache(maxsize=16)
def _last_index(source: str, char: str) -> int:
    return source.rfind(char)


def _closing(source: str, j: int, opener: str, closer: str) -> int | None:
    if _last_index(source, closer) < j:
        return None
    depth = 1
    while j < len(source):
        if source[j] == "\\":
            j += 2
            continue
        depth += source[j] == opener and opener != closer
        depth -= source[j] == closer
        if depth == 0:
            return j
        j += 1
    return None


def _delimited_end(source: str, j: int, parts: int) -> int | None:
    """Return the index just past ``parts`` delimited sections whose first delimiter is at ``j``."""
    opener = source[j]
    end = _closing(source, j + 1, opener, _PAIRS.get(opener, opener))
    if end is None or parts == 1:
        return None if end is None else end + 1
    if opener not in _PAIRS:
        return _delimited_end(source, end, 1)
    k = len(source) - len(source[end + 1 :].lstrip())
    return _delimited_end(source, k, 1) if source[k : k + 1] in _PAIRS else None


def _quote_like(source: str, i: int, out: Sequence[str], kind: RegexLiteral) -> re.Match[str] | None:
    if kind is RegexLiteral.RUBY:
        return _RUBY_PERCENT_LITERAL.match(source, i)
    bound = _tail(out, 8).endswith(("=~", "!~"))
    return (_PERL_BOUND_QUOTE_LIKE if bound else _PERL_QUOTE_LIKE).match(source, i)


def _script_regex_end(source: str, i: int, out: Sequence[str], kind: RegexLiteral) -> int | None:
    quote_like = _quote_like(source, i, out, kind)
    if quote_like:
        two_part = quote_like.groups() and quote_like.group(1) in {"s", "tr", "y"}
        return _delimited_end(source, quote_like.end(), 2 if two_part else 1)
    if source[i] != "/" or not _BEFORE_SCRIPT_REGEX.search(_tail(out, 64)):
        return None
    end = _delimited_end(source, i, 1)
    return end if end is not None and "\n" not in source[i:end] else None


def _script_regex(source: str, i: int, out: Sequence[str], kind: RegexLiteral) -> Span | None:
    end = _script_regex_end(source, i, out, kind)
    if end is None:
        return None
    end = _REGEX_FLAGS.match(source, end).end()
    return Span(end - i, source[i:end])


def _js_regex(source: str, i: int, out: Sequence[str]) -> Span | None:
    found = _REGEX_LITERAL.match(source, i)
    return _whole(found) if found and _BEFORE_REGEX.search(_tail(out, 256)) else None


def literal_span(source: str, i: int, out: Sequence[str], syntax: Syntax, code: CodeStarts) -> Span | None:
    """Return the literal at ``i`` whose text is emitted without being scanned for comments, or None.

    ``code`` returns the offsets in a line where the scanner reads code, so a heredoc opener inside a comment or
    string on a header line opens no body.
    """
    found = None if syntax.verbatim is None else _verbatim(source, i, syntax.verbatim, code)
    if found is not None:
        return found
    if syntax.long_bracket:
        return _whole(_LUA_LONG_STRING.match(source, i))
    if syntax.regex_literal is RegexLiteral.JS:
        return _js_regex(source, i, out)
    if syntax.regex_literal is not None:
        return _script_regex(source, i, out, syntax.regex_literal)
    return None


def _line_breaks(text: str) -> str:
    return _NOT_LINE_BREAK.sub("", text)


def _without_doc_blocks(data: str, doc_block: re.Pattern[str]) -> str:
    parts = []
    j = 0
    while j < len(data):
        doc = doc_block.match(data, j)
        end = doc.end() if doc else _line_end(data, j)
        parts.append(_line_breaks(doc.group(0)) if doc else data[j:end])
        j = end
    return "".join(parts)


def _data_section(source: str, i: int, docs: ScriptDocs) -> Span | None:
    if not docs.data_section.match(source, i):
        return None
    rest = source[i:]
    return Span(len(rest), _without_doc_blocks(rest, docs.doc_block) if docs.pod_in_data else rest)


def line_start_span(source: str, i: int, syntax: Syntax) -> Span | None:
    """Return the doc block at a line start, emitted as its line breaks, or the data section that ends the file.

    A data section is kept whole, except that a language with ``pod_in_data`` loses its doc blocks there too.
    """
    if syntax.docs is None or (i and source[i - 1] != "\n"):
        return None
    doc = syntax.docs.doc_block.match(source, i)
    data = _data_section(source, i, syntax.docs)
    return data or (Span(len(doc.group(0)), _line_breaks(doc.group(0))) if doc else None)


def preamble(source: str, syntax: Syntax) -> str:
    """Return the leading lines the tool reads as instructions: a shebang or Dockerfile parser directives."""
    if syntax.directives is not None:
        return syntax.directives.match(source).group(0)
    if "#" in syntax.line and source.startswith("#!"):
        return source[: _line_end(source, 0)]
    return ""
