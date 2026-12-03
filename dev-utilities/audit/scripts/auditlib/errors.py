from __future__ import annotations

from collections.abc import Sequence


class AuditError(Exception):
    """A failure the CLI reports as one line on stderr with exit status 2."""


class UsageError(AuditError):
    pass


class StateError(AuditError):
    pass


class FindingError(AuditError):
    pass


class BudgetError(AuditError):
    pass


class TrackerError(AuditError):
    pass


class CronError(AuditError):
    pass


class ToolError(AuditError):
    """An external command that could not start, failed, or timed out."""

    def __init__(self, cmd: Sequence[str], returncode: int | None, stderr: str):
        self.cmd = tuple(cmd)
        self.returncode = returncode
        self.stderr = stderr
        super().__init__(f"{' '.join(self.cmd)}: {stderr.strip() or f'exit {returncode}'}")


class ToolTimeout(ToolError):
    pass
