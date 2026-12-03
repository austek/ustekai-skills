from __future__ import annotations

import posixpath
import shlex

SYSTEM_PATH = "/usr/local/bin:/usr/bin:/bin"
DEFAULT_TOOLS = (
    "Read",
    "Grep",
    "Glob",
    "Skill",
    "Agent",
    "Bash(python3 *audit.py *)",
    "Bash(git log *)",
    "Bash(git diff *)",
    "Bash(git ls-files *)",
)
ALLOWED_ACTS = ("report", "issues")


class CronError(ValueError):
    pass


def _check(schedule: str, act: str) -> None:
    if len(schedule.split()) != 5:
        raise CronError(f"schedule must have 5 fields: {schedule!r}")
    if act not in ALLOWED_ACTS:
        raise CronError(f"scheduled runs may only use {ALLOWED_ACTS}, not {act!r}")


def _escape_cron_percent(text: str) -> str:
    return text.replace("%", "\\%")


def _invocation(claude: str) -> str:
    directory = posixpath.dirname(claude)
    if not directory:
        return shlex.quote(claude)
    # npm installs of claude find `node` beside themselves, so their directory joins PATH.
    return f"PATH={shlex.quote(directory)}:${{PATH:+$PATH:}}{SYSTEM_PATH} {shlex.quote(claude)}"


def build_entry(
    schedule: str,
    repo: str,
    budget: str,
    act: str = "report",
    tools: tuple[str, ...] = DEFAULT_TOOLS,
    claude: str = "claude",
) -> str:
    _check(schedule, act)
    prompt = f"/audit --act {act} --resume --new-window --budget {budget}"
    allowed = " ".join(shlex.quote(t) for t in tools)
    run = f"{_invocation(claude)} -p {shlex.quote(prompt)} --allowedTools {allowed} >> .audit/cron.log 2>&1"
    command = f"cd {shlex.quote(repo)} && mkdir -p .audit && {run}"
    return f"{schedule} {_escape_cron_percent(command)} # audit:{_escape_cron_percent(repo)}"


def merge(existing: str, entry: str, repo: str) -> str:
    marker = f"# audit:{_escape_cron_percent(repo)}"
    kept = [line for line in existing.splitlines() if not line.endswith(marker)]
    return "\n".join([*kept, entry]) + "\n"
