from __future__ import annotations

import json
import shutil
from pathlib import Path

from auditlib import proc
from auditlib.errors import AuditError, ToolError

ANCHOR_LEN = 80
AUTO_CONFIDENCE = 0.9
_SEVERITY = {"blocking": "blocker", "high": "high", "medium": "medium", "low": "low", "suggestion": "low"}
_CONFIDENCE = {"auto": 0.9, "candidate": 0.4}


class AuditrUnavailable(AuditError):
    pass


def available() -> bool:
    return shutil.which("auditr") is not None


def _anchor(item: dict) -> str:
    text = item.get("evidence") or item.get("message") or ""
    return " ".join(text.split())[:ANCHOR_LEN]


def _finding(file: str, item: dict) -> dict:
    return {
        "rule": f"auditr/{item['rule_id']}",
        "file": file,
        "anchor": _anchor(item),
        "severity": _SEVERITY.get(item.get("severity", ""), "low"),
        "confidence": _CONFIDENCE.get(item.get("verdict_kind", ""), 0.4),
        "effort": "S",
        "fixable": bool(item.get("suggestion")),
        "summary": item["message"],
        "evidence": item.get("evidence", ""),
    }


def _relative(file: str, root: str) -> str:
    prefix = root.rstrip("/") + "/"
    return file[len(prefix):] if root and file.startswith(prefix) else file


def parse_report(text: str, root: str = "") -> list[dict]:
    files = json.loads(text)["files"]
    return [_finding(_relative(f["file"], root), x) for f in files for x in f.get("findings", [])]


def split_judged(items: list[dict]) -> tuple[list[dict], list[dict]]:
    auto = [i for i in items if i["confidence"] >= AUTO_CONFIDENCE]
    return auto, [i for i in items if i["confidence"] < AUTO_CONFIDENCE]


def scan(root: Path, runner: proc.Runner = proc.run) -> list[dict]:
    try:
        out = runner(["auditr", "scan", str(root), "-f", "json"]).stdout
        return parse_report(out, str(root))
    except (ToolError, json.JSONDecodeError, KeyError, TypeError) as e:
        raise AuditrUnavailable(str(e)) from e
