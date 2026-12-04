"""The comment and literal syntax of each supported language."""

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class RawString(Enum):
    RUST = "rust"
    PYTHON = "python"


class Verbatim(Enum):
    TRIPLE_DOUBLE = "triple_double"
    DART = "dart"
    SWIFT = "swift"
    CSHARP = "csharp"
    TEXT_BLOCK = "text_block"
    HEREDOC = "heredoc"
    SCRIPT_HEREDOC = "script_heredoc"
    PERL_HEREDOC = "perl_heredoc"
    YAML_BLOCK = "yaml_block"


class RegexLiteral(Enum):
    JS = "js"
    PERL = "perl"
    RUBY = "ruby"


@dataclass(frozen=True)
class ScriptDocs:
    """Line-start doc blocks, and the data section that ends the code; ``pod_in_data`` strips doc blocks there too."""

    doc_block: re.Pattern[str]
    data_section: re.Pattern[str]
    pod_in_data: bool = False


@dataclass(frozen=True)
class Syntax:
    """How one language spells comments, and which literals hide comment markers.

    ``comment_after`` limits a line comment to start after one of its characters, ``quote_after`` limits a quote
    to open after one of its characters, and ``escape_prefix`` names the prefixes that make a single-quoted string
    honour backslashes; ``None`` lifts each limit.
    """

    exts: frozenset[str]
    line: tuple[str, ...]
    block: tuple[tuple[str, str], ...] = ()
    nest_block: bool = False
    raw_string: RawString | None = None
    verbatim: Verbatim | None = None
    regex_literal: RegexLiteral | None = None
    docs: ScriptDocs | None = None
    quotes: str = "\"'`"
    comment_after: str | None = None
    quote_after: str | None = None
    escape_prefix: str | None = None
    directives: re.Pattern[str] | None = None
    double_escapes: bool = True
    backslash_escapes: bool = False
    backtick_escapes: bool = False
    apostrophe_in_words: bool = False
    keyword_opens_quote: bool = False
    parameter_expansion: bool = False
    last_index_sigil: bool = False
    line_start_only: bool = False
    long_bracket: bool = False


_C_BLOCK = (("/*", "*/"),)

SYNTAXES: tuple[Syntax, ...] = (
    Syntax(exts=frozenset({".rs"}), line=("//",), block=_C_BLOCK, nest_block=True, raw_string=RawString.RUST),
    Syntax(
        exts=frozenset({
            ".c", ".h", ".cpp", ".hpp", ".cc", ".cxx", ".proto", ".go", ".php", ".zig", ".jsonc",
        }),
        line=("//",),
        block=_C_BLOCK,
    ),
    Syntax(exts=frozenset({".java"}), line=("//",), block=_C_BLOCK, verbatim=Verbatim.TEXT_BLOCK),
    Syntax(exts=frozenset({".cs"}), line=("//",), block=_C_BLOCK, verbatim=Verbatim.CSHARP),
    Syntax(
        exts=frozenset({".scala", ".kt", ".kts"}),
        line=("//",),
        block=_C_BLOCK,
        nest_block=True,
        verbatim=Verbatim.TRIPLE_DOUBLE,
    ),
    Syntax(exts=frozenset({".swift"}), line=("//",), block=_C_BLOCK, nest_block=True, verbatim=Verbatim.SWIFT),
    Syntax(exts=frozenset({".dart"}), line=("//",), block=_C_BLOCK, nest_block=True, verbatim=Verbatim.DART),
    Syntax(
        exts=frozenset({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"}),
        line=("//",),
        block=_C_BLOCK,
        regex_literal=RegexLiteral.JS,
        apostrophe_in_words=True,
        keyword_opens_quote=True,
        backtick_escapes=True,
    ),
    Syntax(exts=frozenset({".py", ".pyw", ".toml", ".r"}), line=("#",), raw_string=RawString.PYTHON),
    Syntax(
        exts=frozenset({".rb"}),
        line=("#",),
        raw_string=RawString.PYTHON,
        verbatim=Verbatim.SCRIPT_HEREDOC,
        regex_literal=RegexLiteral.RUBY,
        docs=ScriptDocs(
            doc_block=re.compile(r"=begin\b(?:[\s\S]*?^=end\b[^\n]*(?:\n|\Z)|[\s\S]*)", re.MULTILINE),
            data_section=re.compile(r"__END__(?=\r?\n|\Z)"),
        ),
    ),
    Syntax(
        exts=frozenset({"dockerfile", ".dockerfile"}),
        line=("#",),
        quotes="",
        line_start_only=True,
        directives=re.compile(r"(?:[ \t]*#[ \t]*(?:syntax|escape|check)[ \t]*=[^\n]*\n)*", re.IGNORECASE),
    ),
    Syntax(
        exts=frozenset({".pl", ".pm"}),
        line=("#",),
        raw_string=RawString.PYTHON,
        verbatim=Verbatim.PERL_HEREDOC,
        regex_literal=RegexLiteral.PERL,
        last_index_sigil=True,
        docs=ScriptDocs(
            doc_block=re.compile(r"=[A-Za-z][^\n]*(?:[\s\S]*?^=cut\b[^\n]*(?:\n|\Z)|[\s\S]*)", re.MULTILINE),
            data_section=re.compile(r"__(?:END|DATA)__\b"),
            pod_in_data=True,
        ),
    ),
    Syntax(
        exts=frozenset({".sh", ".bash", ".zsh"}),
        line=("#",),
        raw_string=RawString.PYTHON,
        verbatim=Verbatim.HEREDOC,
        comment_after=" \t\r\n;&|()<>",
        backslash_escapes=True,
        backtick_escapes=True,
        parameter_expansion=True,
    ),
    Syntax(
        exts=frozenset({".yaml", ".yml"}),
        line=("#",),
        raw_string=RawString.PYTHON,
        verbatim=Verbatim.YAML_BLOCK,
        comment_after=" \t\r\n",
        quote_after=":-[{,?",
    ),
    Syntax(exts=frozenset({".sql"}), line=("--",), block=_C_BLOCK, escape_prefix="Ee", double_escapes=False),
    Syntax(exts=frozenset({".lua"}), line=("--",), long_bracket=True),
    Syntax(exts=frozenset({".hs"}), line=("--",), block=(("{-", "-}"),), nest_block=True, apostrophe_in_words=True),
)


def get_syntax(path: Path) -> Syntax | None:
    """Return the syntax for ``path`` by file name or extension, or None for an unsupported file."""
    keys = {path.name.lower(), path.suffix.lower()}
    return next((syntax for syntax in SYNTAXES if keys & syntax.exts), None)
