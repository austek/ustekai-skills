from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

from auditlib import plan

_MARKER = re.compile(r"<!-- audit-fp:([0-9a-f]+) -->")
# The REST issues endpoint also returns pull requests, and a null body for an empty one.
_ISSUE_ROWS = '.[] | select(.pull_request | not) | {number, state, body: (.body // "")}'


class TrackerError(RuntimeError):
    pass


def unit_label(unit: str) -> str:
    return "audit-fp:" + hashlib.sha256(f"unit:{unit}".encode()).hexdigest()[:12]


def group(items: list[dict], owner: dict | None = None) -> dict[str, list[dict]]:
    mapping = owner or {}
    out: dict[str, list[dict]] = {}
    for item in items:
        key = mapping.get(item["file"]) or plan.shard_key(item["file"])
        out.setdefault(key, []).append(item)
    return out


def render(unit: str, items: list[dict]) -> dict:
    rows = "\n".join(
        f"- `{i['file']}` [{i['severity']}] {i['summary']} <!-- audit-fp:{i['fingerprint']} -->" for i in items
    )
    rules = ", ".join(sorted({i["rule"] for i in items}))
    ac = f"Given `{unit}` is re-audited, when rules {rules} run, then none of the findings above is reported."
    return {
        "unit": unit,
        "title": f"Audit: {len(items)} findings in {unit}",
        "body": f"### Findings\n\n{rows}\n\n### Acceptance criteria\n\n{ac}",
        "label": unit_label(unit),
    }


def _known(entries: list[dict]) -> set[str]:
    return set().union(*(set(_MARKER.findall(e["body"])) for e in entries))


def decide(existing: list[dict], new_fps: set[str]) -> str:
    opened = [e for e in existing if e["state"].upper() == "OPEN"]
    if opened:
        return "skip" if new_fps <= _known(opened) else "update"
    return "regression" if new_fps & _known(existing) else "create"


def detect_tracker(remote_url: str) -> str:
    return "jira" if "collibra" in remote_url.lower() else "github"


class GitHub:
    def __init__(self, runner=subprocess.run, cwd: Path | None = None):
        self._runner = runner
        self._cwd = cwd

    def _gh(self, *args: str) -> str:
        try:
            result = self._runner(["gh", *args], capture_output=True, text=True, cwd=self._cwd)
        except FileNotFoundError as e:
            raise TrackerError("gh CLI not found") from e
        if result.returncode:
            raise TrackerError(result.stderr.strip() or "gh failed")
        return result.stdout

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


def _is_open(entry: dict) -> bool:
    return entry["state"].upper() == "OPEN"


def _target(own: list[dict]) -> int | None:
    return next((e["number"] for e in own if _is_open(e)), None)


def _action(unit: str, items: list[dict], own: list[dict], filed: list[dict], rewritten: set[int]) -> dict:
    covering = [e for e in filed if _is_open(e) and e["number"] not in rewritten | {_target(own)}]
    elsewhere = _known(covering)
    fresh = [i for i in items if i["fingerprint"] not in elsewhere]
    if not fresh:
        return {**render(unit, items), "action": "skip", "existing": own}
    history = own + [e for e in filed if not _is_open(e)]
    verdict = decide(history, {i["fingerprint"] for i in fresh})
    return {**render(unit, fresh), "action": verdict, "existing": own}


def _settle(
    groups: dict[str, list[dict]], owns: dict[str, list[dict]], filed: list[dict], unchanged: set[int]
) -> list[dict]:
    # An update replaces an issue's body, so a finding it listed for another unit is covered only by that
    # unit's own action. Each pass can only add updates, so the loop ends within one pass per unit.
    rewritten: set[int] = set()
    while True:
        actions = [_action(u, items, owns[u], filed, rewritten) for u, items in groups.items()]
        updated = _updated(actions) - unchanged
        if updated <= rewritten:
            return actions
        rewritten |= updated


def _updated(actions: list[dict]) -> set[int]:
    return {_target(a["existing"]) for a in actions if a["action"] == "update"}


def _capped(actions: list[dict], max_issues: int) -> list[dict]:
    kept: list[dict] = []
    remaining = max_issues
    for action in actions:
        if action["action"] == "skip":
            kept.append(action)
        elif remaining > 0:
            kept.append(action)
            remaining -= 1
    return kept


def plan_actions(groups: dict[str, list[dict]], tracker, max_issues: int) -> list[dict]:
    filed = tracker.filed() if groups else []
    owns = {unit: tracker.search(unit_label(unit)) for unit in groups}
    # An update that the cap drops leaves its issue's findings covered; `unchanged` keeps them so on the next pass.
    unchanged: set[int] = set()
    while True:
        actions = _settle(groups, owns, filed, unchanged)
        kept = _capped(actions, max_issues)
        dropped = _updated(actions) - _updated(kept) - unchanged
        if not dropped:
            return kept
        unchanged |= dropped


def apply_actions(actions: list[dict], tracker) -> None:
    for a in actions:
        if a["action"] in ("create", "regression"):
            prefix = "Regression: " if a["action"] == "regression" else ""
            tracker.create(prefix + a["title"], a["body"], a["label"])
        elif a["action"] == "update":
            number = next(e["number"] for e in a["existing"] if e["state"].upper() == "OPEN")
            tracker.edit(number, a["body"])
