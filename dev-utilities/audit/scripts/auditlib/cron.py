from __future__ import annotations

import posixpath
import shlex

from auditlib.errors import CronError

__all__ = ["CronError", "build_entry", "merge"]

SYSTEM_PATH = "/usr/local/bin:/usr/bin:/bin"
DEFAULT_TOOLS = (
    "Read",
    "Grep",
    "Glob",
    "Skill",
    "Agent",
    "Edit(.audit/**)",
    "Edit(//tmp/**)",
    "Bash(python3 *audit.py *)",
    "Bash(git log *)",
    "Bash(git diff *)",
    "Bash(git ls-files *)",
)
ALLOWED_ACTS = ("report", "issues")


def _check(schedule: str, act: str) -> None:
    if len(schedule.split()) != 5:
        raise CronError(f"schedule must have 5 fields: {schedule!r}")
    if act not in ALLOWED_ACTS:
        raise CronError(f"scheduled runs may only use {ALLOWED_ACTS}, not {act!r}")


def _escape_cron_percent(text: str) -> str:
    return text.replace("%", "\\%")


def _invocation(claude: str, node: str | None) -> str:
    # An npm claude starts through `env node`, so node's directory must come before claude's.
    found = [posixpath.dirname(p) for p in (node, claude) if p]
    directories = list(dict.fromkeys(d for d in found if d))
    if not directories:
        return shlex.quote(claude)
    prefix = ":".join(shlex.quote(d) for d in directories)
    return f"PATH={prefix}:${{PATH:+$PATH:}}{SYSTEM_PATH} {shlex.quote(claude)}"


def build_entry(
    schedule: str,
    repo: str,
    budget: str,
    act: str = "report",
    tools: tuple[str, ...] = DEFAULT_TOOLS,
    claude: str = "claude",
    node: str | None = None,
) -> str:
    _check(schedule, act)
    prompt = f"/audit --act {act} --resume --new-window --budget {budget}"
    allowed = " ".join(shlex.quote(t) for t in tools)
    run = f"{_invocation(claude, node)} -p {shlex.quote(prompt)} --allowedTools {allowed} >> .audit/cron.log 2>&1"
    command = f"cd {shlex.quote(repo)} && mkdir -p .audit && {run}"
    return f"{schedule} {_escape_cron_percent(command)} # audit:{_escape_cron_percent(repo)}"


def merge(existing: str, entry: str, repo: str) -> str:
    marker = f"# audit:{_escape_cron_percent(repo)}"
    kept = [line for line in existing.splitlines() if not line.endswith(marker)]
    return "\n".join([*kept, entry]) + "\n"
