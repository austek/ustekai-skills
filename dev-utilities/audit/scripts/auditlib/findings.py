from __future__ import annotations

import hashlib
import json
import posixpath
import re
from pathlib import Path

from auditlib.errors import FindingError

__all__ = ["FindingError", "fingerprint", "load_all", "normalize_path", "read_array", "slug", "validate", "write_unit"]

REQUIRED = ("rule", "file", "anchor", "severity", "confidence", "effort", "fixable", "summary")
SEVERITIES = ("blocker", "high", "medium", "low")
EFFORTS = ("S", "M", "L")


def normalize_path(path: str) -> str:
    unified = re.sub(r"^/{2,}", "/", path.replace("\\", "/"))
    return posixpath.normpath(unified)


def fingerprint(rule: str, file: str, anchor: str) -> str:
    raw = "\0".join((rule, normalize_path(file), anchor))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _check_types(finding: dict) -> None:
    wrong = [k for k in ("rule", "file", "anchor") if not isinstance(finding[k], str)]
    if wrong:
        raise FindingError(f"fields must be strings: {wrong}")
    confidence = finding["confidence"]
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise FindingError(f"bad confidence: {confidence!r}")


def _check(finding: dict) -> None:
    if not isinstance(finding, dict):
        raise FindingError(f"finding must be an object: {finding!r}")
    missing = [k for k in REQUIRED if k not in finding]
    if missing:
        raise FindingError(f"missing fields: {missing}")
    _check_types(finding)
    if finding["severity"] not in SEVERITIES:
        raise FindingError(f"bad severity: {finding['severity']!r}")
    if finding["effort"] not in EFFORTS:
        raise FindingError(f"bad effort: {finding['effort']!r}")
    if not 0 <= finding["confidence"] <= 1:
        raise FindingError(f"bad confidence: {finding['confidence']!r}")


def validate(finding: dict) -> dict:
    _check(finding)
    fp = fingerprint(finding["rule"], finding["file"], finding["anchor"])
    return {**finding, "file": normalize_path(finding["file"]), "fingerprint": fp}


def slug(unit: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", unit).strip("_")
    if clean and clean == unit:
        return clean
    digest = hashlib.sha1(unit.encode()).hexdigest()[:6]
    return f"{clean or 'root'}-{digest}"


def write_unit(findings_dir: Path, unit: str, items: list[dict], kind: str = "") -> Path:
    """Write ``items`` for ``unit``; a ``kind`` such as ``lane`` gets a file name no shard unit can take."""
    path = findings_dir / f"{kind + '+' if kind else ''}{slug(unit)}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([validate(i) for i in items], indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def read_array(path: Path) -> list[dict]:
    """Return the validated findings in the JSON array at ``path``."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        raise FindingError(f"cannot read findings {path}: {e}") from e
    if not isinstance(data, list):
        raise FindingError(f"findings must be a JSON array: {path}")
    try:
        return [validate(f) for f in data]
    except FindingError as e:
        raise FindingError(f"{path.name}: {e}") from e


def load_all(findings_dir: Path) -> list[dict]:
    return [f for p in sorted(findings_dir.glob("*.json")) for f in read_array(p)]
