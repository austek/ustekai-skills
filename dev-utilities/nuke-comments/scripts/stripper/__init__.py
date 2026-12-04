"""Syntax-aware comment removal for C-style, hash-style and dash-style languages."""

from .scan import strip_source
from .syntax import Syntax, get_syntax

__all__ = ["Syntax", "get_syntax", "strip_source"]
