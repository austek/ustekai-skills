#!/usr/bin/env python3
"""Check a saved babysit watch prompt against the scheduled job that `CronList` shows."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path

PROMPT = re.compile(r"babysit-watch ([0-9a-f]{16}) ([^\n]+)")
MIN_LISTED = len("babysit-watch ") + 16 + 1


def digest(body: str) -> str:
    """Return the first 16 hex characters of the SHA-256 of ``body``."""
    return hashlib.sha256(body.encode()).hexdigest()[:16]


def _missing(state: Mapping[str, object]) -> str | None:
    if state.get("state") != "WAITING":
        return "state is not WAITING"
    for key in ("watchPrompt", "watchId", "watchJobId"):
        value = state.get(key)
        if not isinstance(value, str) or not value:
            return f"{key} is missing"
    return None


def _visible(listed: str) -> str:
    return listed.removesuffix("\n").removesuffix("…").removesuffix("...")


def _body_problem(body: str, header: str, target: str, watch_id: str) -> str | None:
    if digest(body) != header:
        return "watchPrompt does not match its digest"
    if not body.casefold().startswith(f"{target}:".casefold()):
        return f"watchPrompt is for another PR than {target}"
    if not re.search(rf"(?<!\S)watchId={re.escape(watch_id)}(?![\w-])", body):
        return "watchPrompt does not carry watchId"
    return None


def check(state: Mapping[str, object], target: str, listed: str) -> str | None:
    """Return why the saved watch prompt must not be run, or ``None`` when it may."""
    problem = _missing(state)
    if problem:
        return problem
    prompt, shown = str(state["watchPrompt"]), _visible(listed)
    match = PROMPT.fullmatch(prompt)
    if not match:
        return "watchPrompt is not in the babysit-watch format"
    if len(shown) < MIN_LISTED or not prompt.startswith(shown):
        return "watchPrompt does not match the scheduled job"
    return _body_problem(match[2], match[1], target, str(state["watchId"]))


def _check_files(state_file: Path, target: str, listed_file: Path) -> tuple[bool, str]:
    """Return ``(True, prompt)`` from the same read that was checked, else ``(False, reason)``."""
    try:
        state = json.loads(state_file.read_text())
        listed = listed_file.read_text()
    except (OSError, ValueError) as error:
        return False, f"cannot read the input: {error}"
    if not isinstance(state, dict):
        return False, "state file is not a JSON object"
    problem = check(state, target, listed)
    return (False, problem) if problem else (True, str(state["watchPrompt"]))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("digest").add_argument("body_file", type=Path)
    checker = commands.add_parser("check")
    checker.add_argument("state_file", type=Path)
    checker.add_argument("target")
    checker.add_argument("listed_file", type=Path)
    return parser


def main(argv: list[str]) -> int:
    args = _parser().parse_args(argv)
    if args.command == "digest":
        print(digest(args.body_file.read_text().removesuffix("\n")))
        return 0
    passed, text = _check_files(args.state_file, args.target, args.listed_file)
    print(text)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
