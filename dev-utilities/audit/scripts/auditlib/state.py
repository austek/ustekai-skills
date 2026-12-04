from __future__ import annotations

import json
import os
from pathlib import Path

from auditlib.errors import StateError
from auditlib.model import AuditState, from_json

NO_PLAN = "no plan found, run `plan` first"


def atomic_write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def save(path: Path, st: AuditState) -> None:
    atomic_write(path, st.to_json())


def load(path: Path) -> AuditState | StateError:
    """Return the saved state, or the reason there is none to use."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return StateError(NO_PLAN)
    except (OSError, UnicodeError) as e:
        return StateError(f"cannot read {path}: {e}")
    try:
        return from_json(json.loads(text))
    except json.JSONDecodeError as e:
        return StateError(f"corrupt audit state {path}: {e}")
    except StateError as e:
        return e
