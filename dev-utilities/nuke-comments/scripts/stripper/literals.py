"""Recognisers for what code holds at one position: comment openers, quotes, and literals kept verbatim.

Each recogniser reads ``source`` at ``i`` and never mutates. ``out`` is the chunk list emitted so far, and the
regex recognisers look back over a fixed number of its chunks.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .syntax import RegexLiteral, ScriptDocs, Syntax, Verbatim

Rescan = Callable[[str], str]


@dataclass(frozen=True)
class Span:
    consumed: int
    text: str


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
# A tab-indented line ends the body only under `<<-`; under `<<` it is body text.
_HEREDOC = re.compile(
    r"""(?<!<)<<(?!<)(-)?[ \t]*\\?(['"]?)([A-Za-z_]\w*)\2(?=[\s;&|<>()])"""
    r"""([^\n]*\n)((?:[^\n]*\n)*?(?(1)\t*)\3(?=\r?\n|$))"""
)
# Ruby and Perl: `<<~` and Ruby's `<<-` allow an indented terminator. Right after a word, `arr<<x` is a shift
# and only an all-caps terminator, as in `print OUT<<EOT`, opens a heredoc.
_SCRIPT_HEREDOC = re.compile(
    r"""(?:(?<![<\w)\]])|(?<=\w)(?=<<[-~]?['"`]?[A-Z_][A-Z0-9_]*['"`]?(?!\w)))"""
    r"""<<([-~])?(['"`]?)([A-Za-z_]\w*)\2(?!\w)"""
    r"""([^\n]*\n)((?:[^\n]*\n)*?(?(1)[ \t]*)\3(?=\r?\n|$))"""
)
_LUA_LONG_STRING = re.compile(r"\[(=*)\[[\s\S]*?\]\1\]")
_EXPANSION_TOKENS = re.compile(r"\\.|'[^']*'|\$\{|\}")
_CSHARP_VERBATIM = re.compile(r'"(?:[^"]|"")*"')
_YAML_BLOCK_HEADER = re.compile(r"[|>][1-9+-]{0,2}(?=[ \t]|\r?\n|$)")
_YAML_INDENT = re.compile(r"[ \t]*(?:-[ \t]+)*")
_PAIRS = {"(": ")", "[": "]", "{": "}", "<": ">"}
_PERL_QUOTE_LIKE = re.compile(r"(?<![\w$@%&>-])(s|tr|y|m|qr)(?=[^\w\s)\]}>,;=])")
_PERL_BOUND_QUOTE_LIKE = re.compile(r"(s|tr|y|m|qr)(?=[^\w\s])")
_RUBY_PERCENT_REGEX = re.compile(r"%r(?=[^\w\s])")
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
    return not _KEYWORD_BEFORE_STRING.search(source, max(i - 16, 0), i)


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


def _yaml_block(source: str, i: int, rescan: Rescan) -> Span | None:
    header = _YAML_BLOCK_HEADER.match(source, i)
    if not header or not _owns_block(source, i):
        return None
    before = _line_before(source, i).rstrip()
    owner_indent = min(len(_YAML_INDENT.match(before).group(0)), len(before) - 1)
    eol = _line_end(source, header.end())
    end = _yaml_block_end(source, eol, owner_indent)
    # Only the header tail is scanned for comments; the block body is emitted verbatim.
    return Span(end - i, source[i : header.end()] + rescan(source[header.end() : eol]) + source[eol:end])


def _heredoc(source: str, i: int, rescan: Rescan, pattern: re.Pattern[str]) -> Span | None:
    found = pattern.match(source, i)
    if not found:
        return None
    # The rest of the header line is ordinary code, so a comment there is removed; the body is kept.
    header = source[i : found.start(4)] + rescan(found.group(4))
    return Span(len(found.group(0)), header + found.group(5))


def _verbatim(source: str, i: int, kind: Verbatim, rescan: Rescan) -> Span | None:
    if kind is Verbatim.HEREDOC:
        return _heredoc(source, i, rescan, _HEREDOC)
    if kind is Verbatim.SCRIPT_HEREDOC:
        return _heredoc(source, i, rescan, _SCRIPT_HEREDOC)
    if kind is Verbatim.YAML_BLOCK:
        return _yaml_block(source, i, rescan)
    return _whole(_MATCHED_STRINGS[kind](source, i))


def _closing(source: str, j: int, opener: str, closer: str) -> int | None:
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
        return _RUBY_PERCENT_REGEX.match(source, i)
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


def literal_span(source: str, i: int, out: Sequence[str], syntax: Syntax, rescan: Rescan) -> Span | None:
    """Return the literal at ``i`` whose text is emitted without being scanned for comments, or None."""
    found = None if syntax.verbatim is None else _verbatim(source, i, syntax.verbatim, rescan)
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
