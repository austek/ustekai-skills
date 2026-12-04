"""Comment removal as a pure function of source text and syntax.

The scanner is a state machine: each state has a step function that reads the source at one position and returns
how much it consumed, the chunks it emits and the next state.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

from .literals import (
    block_opener,
    forget_terminators,
    line_opener,
    line_start_span,
    literal_span,
    preamble,
    quote_opens,
    single_quote_escapes,
)
from .syntax import RawString, Syntax


@dataclass(frozen=True)
class Code:
    pass


@dataclass(frozen=True)
class LineComment:
    pass


@dataclass(frozen=True)
class BlockComment:
    opener: str
    closer: str
    depth: int


@dataclass(frozen=True)
class Quoted:
    quote: str
    escapes: bool


@dataclass(frozen=True)
class Triple:
    quote: str


@dataclass(frozen=True)
class RawRust:
    hashes: int


State = Code | LineComment | BlockComment | Quoted | Triple | RawRust

CODE = Code()
LINE_COMMENT = LineComment()


@dataclass(frozen=True)
class Step:
    consumed: int
    emitted: tuple[str, ...]
    state: State
    rescan: str = ""
    after: str = ""


@dataclass
class _Frame:
    source: str
    sink: list[str]
    after: str
    out: list[str] = field(default_factory=list)
    i: int = 0
    state: State = CODE


CodeRule = Callable[[str, int, Sequence[str], Syntax], Step | None]

_RUST_RAW_OPEN = re.compile(r'r(#*)"')
_LINE = re.compile(r"[^\n]*\n|[^\n]+")


def _escaped_pair(source: str, i: int, out: Sequence[str], syntax: Syntax) -> Step | None:
    if syntax.backslash_escapes and source[i] == "\\" and i + 1 < len(source):
        return Step(2, (source[i : i + 2],), CODE)
    return None


def _raw_rust_open(source: str, i: int, out: Sequence[str], syntax: Syntax) -> Step | None:
    found = _RUST_RAW_OPEN.match(source, i) if syntax.raw_string is RawString.RUST else None
    return Step(len(found.group(0)), (found.group(0),), RawRust(len(found.group(1)))) if found else None


def _triple_open(source: str, i: int, out: Sequence[str], syntax: Syntax) -> Step | None:
    quote = next((q for q in "\"'" if source.startswith(q * 3, i)), None)
    if syntax.raw_string is not RawString.PYTHON or quote is None:
        return None
    return Step(3, (quote * 3,), Triple(quote))


def _line_start(source: str, i: int, out: Sequence[str], syntax: Syntax) -> Step | None:
    span = line_start_span(source, i, syntax)
    return Step(span.consumed, (span.text,), CODE) if span else None


def _block_open(source: str, i: int, out: Sequence[str], syntax: Syntax) -> Step | None:
    pair = block_opener(source, i, syntax)
    return Step(len(pair[0]), (), BlockComment(pair[0], pair[1], 1)) if pair else None


def _line_open(source: str, i: int, out: Sequence[str], syntax: Syntax) -> Step | None:
    delimiter = line_opener(source, i, syntax)
    return Step(len(delimiter), (), LINE_COMMENT) if delimiter else None


def _literal(source: str, i: int, out: Sequence[str], syntax: Syntax) -> Step | None:
    span = literal_span(source, i, out, syntax, lambda text: _code_starts(text, syntax))
    return Step(span.consumed, tuple(span.text), CODE, span.rescan, span.after) if span else None


def _is_lifetime(source: str, i: int, syntax: Syntax) -> bool:
    # A Rust lifetime such as `'a` is never closed, so read as a char literal it would swallow the file.
    return syntax.raw_string is RawString.RUST and source[i + 1 : i + 2] != "\\" and source[i + 2 : i + 3] != "'"


def _escapes(source: str, i: int, syntax: Syntax) -> bool:
    if source[i] == '"':
        return syntax.double_escapes
    if source[i] == "`":
        return syntax.backtick_escapes
    return single_quote_escapes(source, i, syntax)


def _quote(source: str, i: int, out: Sequence[str], syntax: Syntax) -> Step | None:
    c = source[i]
    if c not in "\"'`":
        return None
    if not quote_opens(source, i, syntax) or (c == "'" and _is_lifetime(source, i, syntax)):
        return Step(1, (c,), CODE)
    return Step(1, (c,), Quoted(c, _escapes(source, i, syntax)))


# Block openers go before line openers: Lua's `--[[` also matches its line delimiter.
_CODE_RULES: tuple[CodeRule, ...] = (
    _escaped_pair,
    _raw_rust_open,
    _triple_open,
    _line_start,
    _block_open,
    _line_open,
    _literal,
    _quote,
)


def _code_step(source: str, i: int, out: Sequence[str], syntax: Syntax) -> Step:
    found = (rule(source, i, out, syntax) for rule in _CODE_RULES)
    return next((step for step in found if step is not None), Step(1, (source[i],), CODE))


def _line_comment_step(source: str, i: int) -> Step:
    if source.startswith("\r\n", i):
        return Step(1, ("\r",), LINE_COMMENT)
    if source[i] == "\n":
        return Step(1, ("\n",), CODE)
    return Step(1, (), LINE_COMMENT)


def _block_comment_step(source: str, i: int, state: BlockComment, syntax: Syntax) -> Step:
    if syntax.nest_block and source.startswith(state.opener, i):
        return Step(len(state.opener), (), replace(state, depth=state.depth + 1))
    if source.startswith(state.closer, i):
        depth = state.depth - 1
        return Step(len(state.closer), (), CODE if depth <= 0 else replace(state, depth=depth))
    kept = source[i] == "\n" or source.startswith("\r\n", i)
    return Step(1, (source[i],) if kept else (), state)


def _quoted_step(source: str, i: int, state: Quoted) -> Step:
    c = source[i]
    if c == "\\" and state.escapes and i + 1 < len(source):
        return Step(2, (c, source[i + 1]), state)
    return Step(1, (c,), CODE if c == state.quote else state)


def _triple_step(source: str, i: int, state: Triple) -> Step:
    c = source[i]
    if c == "\\" and i + 1 < len(source):
        return Step(2, (c, source[i + 1]), state)
    if source.startswith(state.quote * 3, i):
        return Step(3, (c, state.quote * 2), CODE)
    return Step(1, (c,), state)


def _raw_rust_step(source: str, i: int, state: RawRust) -> Step:
    closer = "#" * state.hashes
    if source[i] == '"' and source[i + 1 : i + 1 + state.hashes] == closer:
        return Step(1 + state.hashes, ('"', closer), CODE)
    return Step(1, (source[i],), state)


def _step(source: str, i: int, out: Sequence[str], state: State, syntax: Syntax) -> Step:
    match state:
        case Code():
            return _code_step(source, i, out, syntax)
        case LineComment():
            return _line_comment_step(source, i)
        case BlockComment():
            return _block_comment_step(source, i, state, syntax)
        case Quoted():
            return _quoted_step(source, i, state)
        case Triple():
            return _triple_step(source, i, state)
        case RawRust():
            return _raw_rust_step(source, i, state)


def _code_starts(text: str, syntax: Syntax) -> frozenset[int]:
    # Without verbatim literals this walk never nests, so finding the code in a heredoc header cannot recurse.
    plain = replace(syntax, verbatim=None)
    out: list[str] = []
    starts: list[int] = []
    i, state = 0, CODE
    while i < len(text):
        if isinstance(state, Code):
            starts.append(i)
        step = _step(text, i, out, state, plain)
        out.extend(step.emitted)
        i, state = i + step.consumed, step.state
    return frozenset(starts)


def scan(source: str, syntax: Syntax) -> str:
    """Return ``source`` with its comments removed; every line break survives."""
    result: list[str] = []
    frames = [_Frame(source, result, "")]
    try:
        while frames:
            _run(frames, syntax)
    finally:
        forget_terminators()
    return "".join(result)


def _run(frames: list[_Frame], syntax: Syntax) -> None:
    frame = frames.pop()
    while frame.i < len(frame.source):
        step = _step(frame.source, frame.i, frame.out, frame.state, syntax)
        frame.out.extend(step.emitted)
        frame.i += step.consumed
        frame.state = step.state
        if step.rescan or step.after:
            frames.extend(_nested(frame, step))
            return
    frame.sink.extend("".join(frame.out) + frame.after)


def _nested(frame: _Frame, step: Step) -> list[_Frame]:
    if frame.i < len(frame.source):
        return [frame, _Frame(step.rescan, frame.out, step.after)]
    # A finished frame hands its place to the rescan, so a line of nested block headers never deepens the stack.
    frame.sink.extend("".join(frame.out))
    return [_Frame(step.rescan, frame.sink, step.after + frame.after)]


def _drop_emptied_lines(original: str, cleaned: str) -> str:
    pairs = zip(_LINE.findall(original), _LINE.findall(cleaned))
    return "".join(clean for orig, clean in pairs if clean.strip() or not orig.strip())


def strip_source(source: str, syntax: Syntax) -> str:
    """Return ``source`` without comments, dropping each line that held only a comment."""
    head = preamble(source, syntax)
    body = source[len(head) :]
    return head + _drop_emptied_lines(body, scan(body, syntax))
