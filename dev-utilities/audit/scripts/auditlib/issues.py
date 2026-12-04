from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol

from auditlib import plan, proc
from auditlib.errors import ToolError, TrackerError

__all__ = ["Action", "Draft", "GitHub", "Kind", "Tracker", "TrackerError", "plan_actions"]

_MARKER = re.compile(r"<!-- audit-fp:([0-9a-f]+) -->")
# The REST issues endpoint also returns pull requests, and a null body for an empty one.
_ISSUE_ROWS = '.[] | select(.pull_request | not) | {number, state, body: (.body // "")}'


class Kind(str, Enum):
    CREATE = "create"
    REGRESSION = "regression"
    UPDATE = "update"
    SKIP = "skip"


@dataclass(frozen=True)
class Draft:
    unit: str
    title: str
    body: str
    label: str

    def to_json(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Action:
    kind: Kind
    draft: Draft
    target: int | None

    def summary(self) -> dict:
        return {"unit": self.draft.unit, "title": self.draft.title, "action": self.kind.value}


class Tracker(Protocol):
    def search(self, label: str) -> list[dict]: ...
    def filed(self) -> list[dict]: ...
    def create(self, title: str, body: str, label: str) -> None: ...
    def edit(self, number: int, body: str) -> None: ...


def unit_label(unit: str) -> str:
    return "audit-fp:" + hashlib.sha256(f"unit:{unit}".encode()).hexdigest()[:12]


def group(items: list[dict], owner: dict | None = None) -> dict[str, list[dict]]:
    mapping = owner or {}
    out: dict[str, list[dict]] = {}
    for item in items:
        key = mapping.get(item["file"]) or plan.shard_key(item["file"])
        out.setdefault(key, []).append(item)
    return out


def render(unit: str, items: list[dict]) -> Draft:
    rows = "\n".join(
        f"- `{i['file']}` [{i['severity']}] {i['summary']} <!-- audit-fp:{i['fingerprint']} -->" for i in items
    )
    rules = ", ".join(sorted({i["rule"] for i in items}))
    ac = f"Given `{unit}` is re-audited, when rules {rules} run, then none of the findings above is reported."
    body = f"### Findings\n\n{rows}\n\n### Acceptance criteria\n\n{ac}"
    return Draft(unit, f"Audit: {len(items)} findings in {unit}", body, unit_label(unit))


def _known(entries: list[dict]) -> set[str]:
    return set().union(*(set(_MARKER.findall(e["body"])) for e in entries))


def _is_open(entry: dict) -> bool:
    return entry["state"].upper() == "OPEN"


def decide(existing: list[dict], new_fps: set[str]) -> Kind:
    opened = [e for e in existing if _is_open(e)]
    if opened:
        return Kind.SKIP if new_fps <= _known(opened) else Kind.UPDATE
    return Kind.REGRESSION if new_fps & _known(existing) else Kind.CREATE


def detect_tracker(remote_url: str) -> str:
    return "jira" if "collibra" in remote_url.lower() else "github"


class GitHub:
    def __init__(self, runner: proc.Runner = proc.run, cwd: Path | None = None):
        self._runner = runner
        self._cwd = cwd

    def _gh(self, *args: str) -> str:
        try:
            return proc.output(["gh", *args], self._runner, cwd=self._cwd)
        except ToolError as e:
            raise TrackerError(e.stderr.strip() or "gh failed") from e

    def search(self, label: str) -> list[dict]:
        out = self._gh("issue", "list", "--label", label, "--state", "all", "--json", "number,state,body")
        return json.loads(out or "[]")

    def filed(self) -> list[dict]:
        """Return every issue that carries a finding marker, whichever unit filed it."""
        out = self._gh("api", "--paginate", "repos/{owner}/{repo}/issues?state=all&per_page=100", "--jq", _ISSUE_ROWS)
        # `splitlines` would also break on U+0085 and U+2028, which JSON leaves unescaped.
        entries = [json.loads(line) for line in out.split("\n") if line]
        return [e for e in entries if _MARKER.search(e["body"])]

    def create(self, title: str, body: str, label: str) -> None:
        self._gh("label", "create", label, "--force")
        self._gh("issue", "create", "--title", title, "--body", body, "--label", label)

    def edit(self, number: int, body: str) -> None:
        self._gh("issue", "edit", str(number), "--body", body)


def _target(own: list[dict]) -> int | None:
    return next((e["number"] for e in own if _is_open(e)), None)


def _action(unit: str, items: list[dict], own: list[dict], filed: list[dict], rewritten: set[int]) -> Action:
    covering = [e for e in filed if _is_open(e) and e["number"] not in rewritten | {_target(own)}]
    elsewhere = _known(covering)
    fresh = [i for i in items if i["fingerprint"] not in elsewhere]
    if not fresh:
        return Action(Kind.SKIP, render(unit, items), _target(own))
    history = own + [e for e in filed if not _is_open(e)]
    return Action(decide(history, {i["fingerprint"] for i in fresh}), render(unit, fresh), _target(own))


def _updated(actions: list[Action]) -> set[int]:
    return {a.target for a in actions if a.kind is Kind.UPDATE and a.target is not None}


def _settle(
    groups: dict[str, list[dict]], owns: dict[str, list[dict]], filed: list[dict], unchanged: set[int]
) -> list[Action]:
    # An update replaces an issue's body, so a finding it listed for another unit is covered only by that
    # unit's own action. Each pass can only add updates, so the loop ends within one pass per unit.
    rewritten: set[int] = set()
    while True:
        actions = [_action(u, items, owns[u], filed, rewritten) for u, items in groups.items()]
        updated = _updated(actions) - unchanged
        if updated <= rewritten:
            return actions
        rewritten |= updated


def _capped(actions: list[Action], max_issues: int) -> list[Action]:
    actionable = [a for a in actions if a.kind is not Kind.SKIP][:max(0, max_issues)]
    return [a for a in actions if a.kind is Kind.SKIP or a in actionable]


def choose_actions(
    groups: dict[str, list[dict]], owns: dict[str, list[dict]], filed: list[dict], max_issues: int
) -> list[Action]:
    """Decide each unit's action from the issues already filed, creating or updating at most ``max_issues``."""
    # An update that the cap drops leaves its issue's findings covered; `unchanged` keeps them so on the next pass.
    unchanged: set[int] = set()
    while True:
        actions = _settle(groups, owns, filed, unchanged)
        kept = _capped(actions, max_issues)
        dropped = _updated(actions) - _updated(kept) - unchanged
        if not dropped:
            return kept
        unchanged |= dropped


def plan_actions(groups: dict[str, list[dict]], tracker: Tracker, max_issues: int) -> list[Action]:
    filed = tracker.filed() if groups else []
    owns = {unit: tracker.search(unit_label(unit)) for unit in groups}
    return choose_actions(groups, owns, filed, max_issues)


def apply_actions(actions: list[Action], tracker: Tracker) -> None:
    for a in actions:
        if a.kind in (Kind.CREATE, Kind.REGRESSION):
            prefix = "Regression: " if a.kind is Kind.REGRESSION else ""
            tracker.create(prefix + a.draft.title, a.draft.body, a.draft.label)
        elif a.kind is Kind.UPDATE and a.target is not None:
            tracker.edit(a.target, a.draft.body)
