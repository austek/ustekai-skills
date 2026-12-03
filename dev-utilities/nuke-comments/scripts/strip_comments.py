#!/usr/bin/env python3
"""strip-comments: Syntax-aware comment remover for multiple programming languages.

Supports:
- C-style (// and /* */): Rust, Java, Scala, C, C++, C#, Go, JS, TS, Proto, Kotlin, Swift, PHP, etc.
- Hash-style (#): Python, Bash/Shell, YAML, Ruby, Perl, R, Dockerfile, etc.
- SQL / Lua (--): SQL, Lua, Haskell
"""

import os
import re
import sys
from pathlib import Path

SYNTAX_CONFIG = {
    "rust": {
        "exts": {".rs"},
        "line": ["//"],
        "block": [("/*", "*/")],
        "nest_block": True,
        "raw_string": "rust",
    },
    "c_family": {
        "exts": {
            ".c", ".h", ".cpp", ".hpp", ".cc", ".cxx", ".java", ".proto", ".go", ".cs",
            ".php", ".zig", ".jsonc",
        },
        "line": ["//"],
        "block": [("/*", "*/")],
        "nest_block": False,
        "raw_string": None,
    },
    "c_nesting": {
        "exts": {".scala", ".kt", ".kts"},
        "line": ["//"],
        "block": [("/*", "*/")],
        "nest_block": True,
        "raw_string": None,
        "verbatim": "triple_double",
    },
    "swift": {
        "exts": {".swift"},
        "line": ["//"],
        "block": [("/*", "*/")],
        "nest_block": True,
        "raw_string": None,
        "verbatim": "swift",
    },
    "dart": {
        "exts": {".dart"},
        "line": ["//"],
        "block": [("/*", "*/")],
        "nest_block": True,
        "raw_string": None,
        "verbatim": "dart",
    },
    "javascript": {
        "exts": {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"},
        "line": ["//"],
        "block": [("/*", "*/")],
        "nest_block": False,
        "raw_string": None,
        "regex_literal": True,
    },
    "hash_family": {
        "exts": {
            ".py", ".pyw", ".rb", ".toml", ".r", "dockerfile", ".dockerfile",
        },
        "line": ["#"],
        "block": [],
        "nest_block": False,
        "raw_string": "python",
    },
    "perl": {
        "exts": {".pl", ".pm"},
        "line": ["#"],
        "block": [],
        "nest_block": False,
        "raw_string": "python",
        "last_index_sigil": True,
    },
    "shell": {
        "exts": {".sh", ".bash", ".zsh"},
        "line": ["#"],
        "block": [],
        "nest_block": False,
        "raw_string": "python",
        "comment_after": " \t\r\n;&|()<>",
        "backslash_escapes": True,
        "parameter_expansion": True,
        "verbatim": "heredoc",
    },
    "yaml": {
        "exts": {".yaml", ".yml"},
        "line": ["#"],
        "block": [],
        "nest_block": False,
        "raw_string": "python",
        "comment_after": " \t\r\n",
    },
    "sql": {
        "exts": {".sql"},
        "line": ["--"],
        "block": [("/*", "*/")],
        "nest_block": False,
        "raw_string": None,
    },
    "lua": {
        "exts": {".lua"},
        "line": ["--"],
        "block": [],
        "nest_block": False,
        "raw_string": None,
        "long_bracket": True,
    },
    "haskell": {
        "exts": {".hs"},
        "line": ["--"],
        "block": [("{-", "-}")],
        "nest_block": True,
        "raw_string": None,
    },
}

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
_LUA_LONG_STRING = re.compile(r"\[(=*)\[[\s\S]*?\]\1\]")
_EXPANSION_TOKENS = re.compile(r"\\.|'[^']*'|\$\{|\}")

IGNORED_DIRS = {
    ".git", "target", "node_modules", ".build", "build", "dist", ".idea", ".vscode",
    ".venv", "venv", "__pycache__",
}


def get_syntax(path: Path):
    name = path.name.lower()
    ext = path.suffix.lower()
    for config in SYNTAX_CONFIG.values():
        if ext in config["exts"] or name in config["exts"]:
            return config
    return None


def block_opener(source: str, i: int, cfg: dict) -> tuple[str, str] | None:
    if cfg.get("long_bracket"):
        found = _LUA_LONG_COMMENT.match(source, i)
        return (found.group(0), f"]{found.group(1)}]") if found else None
    # The compiler reads Haskell pragmas, so removing one changes the program.
    if source.startswith("{-#", i):
        return None
    return next((pair for pair in cfg["block"] if source.startswith(pair[0], i)), None)


def _inside_word(source: str, i: int, cfg: dict) -> bool:
    after = cfg.get("comment_after")
    if not after or i == 0:
        return False
    escaped = cfg.get("backslash_escapes") and i > 1 and source[i - 2] == "\\"
    return source[i - 1] not in after or bool(escaped)


def _expansion_depth(text: str) -> int:
    depth = 0
    for token in (m.group(0) for m in _EXPANSION_TOKENS.finditer(text)):
        depth = depth + 1 if token == "${" else max(depth - 1, 0) if token == "}" else depth
    return depth


def _inside_expansion(source: str, i: int, cfg: dict) -> bool:
    if not cfg.get("parameter_expansion"):
        return False
    return _expansion_depth(source[source.rfind("\n", 0, i) + 1 : i]) > 0


def _after_sigil(source: str, i: int, cfg: dict) -> bool:
    return bool(cfg.get("last_index_sigil")) and source[i - 1 : i] == "$"


def line_opener(source: str, i: int, cfg: dict) -> str | None:
    found = next((d for d in cfg["line"] if source.startswith(d, i)), None)
    inside_code = _inside_word(source, i, cfg) or _inside_expansion(source, i, cfg) or _after_sigil(source, i, cfg)
    if not found or inside_code:
        return None
    return found


def _is_raw_prefix(source: str, i: int) -> bool:
    return i > 0 and source[i - 1] == "r" and (i == 1 or not re.match(r"[\w$]", source[i - 2]))


def _dart_string(source: str, i: int) -> re.Match | None:
    return (_TRIPLE_EITHER if _is_raw_prefix(source, i) else _TRIPLE_EITHER_ESCAPED).match(source, i)


def _swift_string(source: str, i: int) -> re.Match | None:
    if not source.startswith('"""', i):
        return None
    start = i
    while start > 0 and source[start - 1] == "#":
        start -= 1
    hashes = i - start
    if not hashes:
        return _TRIPLE_DOUBLE_ESCAPED.match(source, i)
    # In `#"""` strings a backslash escapes nothing, and only `"""` plus the same `#` run closes them.
    return re.compile(r'"""[\s\S]*?"""' + "#" * hashes).match(source, i)


_VERBATIM = {"triple_double": _TRIPLE_DOUBLE.match, "dart": _dart_string, "swift": _swift_string}


def _heredoc(source: str, i: int, cfg: dict) -> tuple[int, str] | None:
    found = _HEREDOC.match(source, i)
    if not found:
        return None
    # The rest of the header line is ordinary shell, so a comment there is removed; the body is kept.
    header = source[i : found.start(4)] + _scan(found.group(4), cfg)
    return len(found.group(0)), header + found.group(5)


def _verbatim(source: str, i: int, cfg: dict) -> tuple[int, str] | None:
    kind = cfg["verbatim"]
    if kind == "heredoc":
        return _heredoc(source, i, cfg)
    found = _VERBATIM[kind](source, i)
    return (len(found.group(0)), found.group(0)) if found else None


def literal_span(source: str, i: int, out: list[str], cfg: dict) -> tuple[int, str] | None:
    """Return how many source characters the literal at ``i`` spans and the text to emit for it."""
    if cfg.get("verbatim"):
        return _verbatim(source, i, cfg)
    if cfg.get("long_bracket"):
        found = _LUA_LONG_STRING.match(source, i)
        return (len(found.group(0)), found.group(0)) if found else None
    if not cfg.get("regex_literal"):
        return None
    found = _REGEX_LITERAL.match(source, i)
    if found and _BEFORE_REGEX.search("".join(out[-256:]).rstrip()):
        return len(found.group(0)), found.group(0)
    return None


def strip_source(source: str, cfg: dict) -> str:
    shebang = ""
    if "#" in cfg["line"] and source.startswith("#!"):
        newline_idx = source.find("\n")
        if newline_idx == -1:
            return source
        shebang = source[: newline_idx + 1]
        source = source[newline_idx + 1 :]
    return shebang + remove_comment_blank_lines(source, _scan(source, cfg))


def _scan(source: str, cfg: dict) -> str:
    out = []
    i = 0
    n = len(source)

    nest_block = cfg["nest_block"]
    raw_mode = cfg["raw_string"]

    STATE_CODE = 0
    STATE_STR_SINGLE = 1
    STATE_STR_DOUBLE = 2
    STATE_STR_BACKTICK = 3
    STATE_STR_TRIPLE_SINGLE = 4
    STATE_STR_TRIPLE_DOUBLE = 5
    STATE_STR_RAW_RUST = 6
    STATE_LINE_COMMENT = 7
    STATE_BLOCK_COMMENT = 8

    state = STATE_CODE
    comment_depth = 0
    raw_rust_hashes = 0
    active_block_open = ""
    active_block_close = ""
    shell = cfg.get("backslash_escapes")
    single_escapes = True

    while i < n:
        c = source[i]
        c_next = source[i + 1] if i + 1 < n else ""
        c_next2 = source[i + 2] if i + 2 < n else ""

        if state == STATE_CODE:
            if shell and c == "\\" and c_next:
                out.append(c + c_next)
                i += 2
                continue

            if raw_mode == "rust" and c == "r" and (c_next == '"' or c_next == "#"):
                hashes = 0
                idx = i + 1
                while idx < n and source[idx] == "#":
                    hashes += 1
                    idx += 1
                if idx < n and source[idx] == '"':
                    state = STATE_STR_RAW_RUST
                    raw_rust_hashes = hashes
                    out.append(source[i : idx + 1])
                    i = idx + 1
                    continue

            if raw_mode == "python":
                if c == '"' and c_next == '"' and c_next2 == '"':
                    state = STATE_STR_TRIPLE_DOUBLE
                    out.append('"""')
                    i += 3
                    continue
                if c == "'" and c_next == "'" and c_next2 == "'":
                    state = STATE_STR_TRIPLE_SINGLE
                    out.append("'''")
                    i += 3
                    continue

            # Block openers go first: Lua's `--[[` also matches its line delimiter.
            block = block_opener(source, i, cfg)
            if block:
                state = STATE_BLOCK_COMMENT
                active_block_open, active_block_close = block
                comment_depth = 1
                i += len(active_block_open)
                continue

            line = line_opener(source, i, cfg)
            if line:
                state = STATE_LINE_COMMENT
                i += len(line)
                continue

            literal = literal_span(source, i, out, cfg)
            if literal:
                consumed, emitted = literal
                out.extend(emitted)
                i += consumed
                continue

            if c == '"':
                state = STATE_STR_DOUBLE
                out.append(c)
                i += 1
                continue
            if c == "'":
                is_lifetime = (
                    raw_mode == "rust"
                    and c_next != "\\"
                    and c_next2 != "'"
                )
                if is_lifetime:
                    # Rust lifetime (`'a`, `'static`, ...) looks like a char-literal
                    # start but is never closed — treating it as a string would make
                    # STATE_STR_SINGLE consume the rest of the file waiting to close.
                    out.append(c)
                    i += 1
                    continue
                state = STATE_STR_SINGLE
                # In shell only `$'...'` lets a backslash escape the closing quote.
                single_escapes = not shell or source[i - 1 : i] == "$"
                out.append(c)
                i += 1
                continue
            if c == "`":
                state = STATE_STR_BACKTICK
                out.append(c)
                i += 1
                continue

            out.append(c)
            i += 1

        elif state == STATE_LINE_COMMENT:
            if c == "\n":
                out.append("\n")
                state = STATE_CODE
            i += 1

        elif state == STATE_BLOCK_COMMENT:
            if nest_block and source.startswith(active_block_open, i):
                comment_depth += 1
                i += len(active_block_open)
            elif source.startswith(active_block_close, i):
                comment_depth -= 1
                i += len(active_block_close)
                if comment_depth <= 0:
                    state = STATE_CODE
            else:
                if c == "\n":
                    out.append("\n")
                i += 1

        elif state == STATE_STR_DOUBLE:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(c_next)
                i += 2
                continue
            if c == '"':
                state = STATE_CODE
            i += 1

        elif state == STATE_STR_SINGLE:
            out.append(c)
            if c == "\\" and single_escapes and i + 1 < n:
                out.append(c_next)
                i += 2
                continue
            if c == "'":
                state = STATE_CODE
            i += 1

        elif state == STATE_STR_BACKTICK:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(c_next)
                i += 2
                continue
            if c == "`":
                state = STATE_CODE
            i += 1

        elif state == STATE_STR_TRIPLE_DOUBLE:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(c_next)
                i += 2
                continue
            if c == '"' and c_next == '"' and c_next2 == '"':
                out.append('""')
                i += 3
                state = STATE_CODE
                continue
            i += 1

        elif state == STATE_STR_TRIPLE_SINGLE:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(c_next)
                i += 2
                continue
            if c == "'" and c_next == "'" and c_next2 == "'":
                out.append("''")
                i += 3
                state = STATE_CODE
                continue
            i += 1

        elif state == STATE_STR_RAW_RUST:
            out.append(c)
            if c == '"' and source[i + 1 : i + 1 + raw_rust_hashes] == "#" * raw_rust_hashes:
                out.append("#" * raw_rust_hashes)
                i += 1 + raw_rust_hashes
                state = STATE_CODE
                continue
            i += 1

    return "".join(out)


def remove_comment_blank_lines(original: str, cleaned: str) -> str:
    """Drop lines that became blank solely because a comment was removed,
    while preserving lines that were already blank in the original."""
    orig_lines = original.splitlines(keepends=True)
    clean_lines = cleaned.splitlines(keepends=True)
    result = []
    for orig_line, clean_line in zip(orig_lines, clean_lines):
        if clean_line.strip() == "" and orig_line.strip() != "":
            continue
        result.append(clean_line)
    return "".join(result)


def find_files(target: Path):
    if target.is_file():
        if get_syntax(target):
            yield target
        return
    for root, dirs, files in os.walk(target):
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]
        for file in files:
            p = Path(root) / file
            if get_syntax(p):
                yield p


def main():
    args = sys.argv[1:]
    if not args or "-h" in args or "--help" in args:
        print(
            "Usage: strip_comments.py [-i|--in-place] <path ...>\n\n"
            "Options:\n"
            "  -i, --in-place   Modify files in-place (default: write to stdout)\n"
            "  -h, --help       Show this help"
        )
        sys.exit(0)

    in_place = "-i" in args or "--in-place" in args
    targets = [a for a in args if a not in ("-i", "--in-place")]

    if not targets:
        print("Error: No paths provided.", file=sys.stderr)
        sys.exit(1)

    for target_str in targets:
        target = Path(target_str)
        if not target.exists():
            print(f"Warning: path not found: {target}", file=sys.stderr)
            continue
        for path in find_files(target):
            cfg = get_syntax(path)
            if not cfg:
                continue
            try:
                content = path.read_text(encoding="utf-8")
                cleaned = strip_source(content, cfg)
                if in_place:
                    path.write_text(cleaned, encoding="utf-8")
                    print(f"Stripped: {path}")
                else:
                    sys.stdout.write(cleaned)
            except Exception as e:  # noqa: BLE001 -- one bad file must not abort the batch
                print(f"Error reading {path}: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
