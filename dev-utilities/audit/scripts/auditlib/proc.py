from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from auditlib.errors import ToolError, ToolTimeout

DEFAULT_TIMEOUT = 600


@dataclass(frozen=True)
class Result:
    returncode: int
    stdout: str
    stderr: str


Runner = Callable[..., Result]


def run(
    cmd: Sequence[str], *, cwd: Path | None = None, stdin: str | None = None, timeout: float = DEFAULT_TIMEOUT
) -> Result:
    """Run ``cmd`` to completion; a nonzero exit is returned, a binary that cannot start or a timeout raises."""
    try:
        done = subprocess.run(
            list(cmd), cwd=cwd, input=stdin, capture_output=True, timeout=timeout, check=False,
            text=True, encoding="utf-8", errors="surrogateescape",
        )
    except FileNotFoundError as e:
        raise ToolError(cmd, None, f"{cmd[0]} not found") from e
    except OSError as e:
        raise ToolError(cmd, None, f"{cmd[0]} cannot start: {e}") from e
    except subprocess.TimeoutExpired as e:
        raise ToolTimeout(cmd, None, f"timed out after {timeout}s") from e
    return Result(done.returncode, done.stdout, done.stderr)


def output(cmd: Sequence[str], runner: Runner = run, **kwargs) -> str:
    """Return the stdout of ``cmd``, raising ``ToolError`` on a nonzero exit."""
    result = runner(cmd, **kwargs)
    if result.returncode:
        raise ToolError(cmd, result.returncode, result.stderr)
    return result.stdout
