#!/usr/bin/env python3
"""Strip every comment from source files, printing the result or rewriting each file in place.

Exit status: 0 when every file was stripped, 1 when a file could not be read or written, 2 on a usage error or a
path that does not exist, in which case no file is touched.
"""

import argparse
import os
import shutil
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

from stripper import Syntax, get_syntax, strip_source

IGNORED_DIRS = frozenset({
    ".git", "target", "node_modules", ".build", "build", "dist", ".idea", ".vscode",
    ".venv", "venv", "__pycache__",
})


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="strip_comments.py", description=__doc__)
    parser.add_argument("-i", "--in-place", action="store_true", help="rewrite each file instead of printing it")
    parser.add_argument("paths", nargs="+", type=Path, help="files or directories; directories are walked")
    return parser


def _supported(path: Path) -> Iterator[tuple[Path, Syntax]]:
    syntax = get_syntax(path)
    if syntax is not None:
        yield path, syntax


def find_files(target: Path) -> Iterator[tuple[Path, Syntax]]:
    """Yield each supported file under ``target``, skipping build, dependency and hidden directories."""
    if target.is_file():
        yield from _supported(target)
        return
    for root, dirs, files in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS and not d.startswith("."))
        for name in sorted(files):
            yield from _supported(Path(root) / name)


def _write_atomically(link_or_file: Path, text: str) -> None:
    path = link_or_file.resolve()
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, prefix=f".{path.name}.", delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write(text.encode("utf-8"))
            tmp.close()
            shutil.copymode(path, temp)
            os.replace(temp, path)
        except OSError:
            temp.unlink(missing_ok=True)
            raise


def _strip(path: Path, syntax: Syntax, in_place: bool) -> None:
    content = path.read_bytes().decode("utf-8")
    cleaned = strip_source(content, syntax)
    if not in_place:
        sys.stdout.write(cleaned)
    elif cleaned != content:
        _write_atomically(path, cleaned)
        print(f"Stripped: {path}")


def _strip_reporting(path: Path, syntax: Syntax, in_place: bool) -> bool:
    try:
        _strip(path, syntax, in_place)
    except (OSError, UnicodeError) as e:
        print(f"Error: {path}: {e}", file=sys.stderr)
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    missing = [path for path in args.paths if not path.exists()]
    for path in missing:
        print(f"Error: path not found: {path}", file=sys.stderr)
    if missing:
        return 2
    files = [found for target in args.paths for found in find_files(target)]
    results = [_strip_reporting(path, syntax, args.in_place) for path, syntax in files]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
