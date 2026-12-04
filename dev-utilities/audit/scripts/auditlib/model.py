from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import Enum

from auditlib.budget import Budget, saved_number
from auditlib.errors import AuditError, StateError

SOFT_LIMIT = 0.9


class UnitStatus(str, Enum):
    PENDING = "pending"
    DONE = "done"
    FAILED = "failed"


class Verdict(str, Enum):
    RUN = "run"
    STOP = "stop"
    SKIP = "skip"
    EXHAUSTED = "exhausted"
    DONE = "done"


@dataclass(frozen=True)
class UnitMeta:
    files: tuple[str, ...]
    est_cost: int
    score: int = 0
    oversize: bool = False

    def to_json(self) -> dict:
        return {"files": list(self.files), "est_cost": self.est_cost, "score": self.score, "oversize": self.oversize}


@dataclass(frozen=True)
class AuditState:
    budget: Budget
    root: str = ""
    unit_per_token: float = 1.0
    spent: float = 0
    units: Mapping[str, UnitStatus] = field(default_factory=dict)
    meta: Mapping[str, UnitMeta] = field(default_factory=dict)
    lanes: tuple[str, ...] = ()
    lanes_done: tuple[str, ...] = ()
    act: str = "report"
    forwarded: Mapping[str, str] = field(default_factory=dict)
    stacks: tuple[str, ...] = ()
    ratios: tuple[float, ...] = ()
    previous_findings: bool = False

    def pending(self) -> list[str]:
        return [u for u, s in self.units.items() if s is UnitStatus.PENDING]

    def lanes_pending(self) -> list[str]:
        return [x for x in self.lanes if x not in self.lanes_done]

    def mark(self, unit: str, status: UnitStatus, spent: float) -> AuditState:
        return replace(self, spent=self.spent + spent, units={**self.units, unit: status})

    def mark_lane(self, lane: str, spent: float) -> AuditState:
        return replace(self, spent=self.spent + spent, lanes_done=tuple(sorted({*self.lanes_done, lane})))

    def owner(self) -> dict[str, str]:
        return {f: unit for unit, m in self.meta.items() for f in m.files}

    def to_json(self) -> dict:
        return {
            "budget": self.budget.to_json(),
            "root": self.root,
            "unit_per_token": self.unit_per_token,
            "spent": self.spent,
            "units": {u: s.value for u, s in self.units.items()},
            "units_meta": {u: m.to_json() for u, m in self.meta.items()},
            "lanes": list(self.lanes),
            "lanes_done": list(self.lanes_done),
            "act": self.act,
            "with": dict(self.forwarded),
            "stacks": list(self.stacks),
            "ratios": list(self.ratios),
            "previous_findings": self.previous_findings,
        }


def new_state(units: list[str], budget: Budget) -> AuditState:
    return AuditState(budget=budget, units={u: UnitStatus.PENDING for u in units})


def _meta(data: Mapping) -> UnitMeta:
    return UnitMeta(tuple(data["files"]), data["est_cost"], data.get("score", 0), data.get("oversize", False))


def _fields(data: Mapping) -> dict:
    return {
        "budget": Budget.from_json(data["budget"]),
        "root": data.get("root", ""),
        "unit_per_token": saved_number(data.get("unit_per_token", 1.0), "unit_per_token"),
        "spent": saved_number(data["spent"], "spent", zero_ok=True),
        "units": {u: UnitStatus(s) for u, s in data["units"].items()},
        "meta": {u: _meta(m) for u, m in data.get("units_meta", {}).items()},
        "lanes": tuple(data.get("lanes", ())),
        "lanes_done": tuple(data.get("lanes_done", ())),
        "act": data.get("act", "report"),
        "forwarded": dict(data.get("with", {})),
        "stacks": tuple(data.get("stacks", ())),
        "ratios": tuple(data.get("ratios", ())),
        "previous_findings": bool(data.get("previous_findings", False)),
    }


def from_json(data: object) -> AuditState:
    if not isinstance(data, Mapping):
        raise StateError(f"state must be a JSON object, not {type(data).__name__}")
    try:
        return AuditState(**_fields(data))
    except (AuditError, KeyError, TypeError, ValueError, AttributeError) as e:
        raise StateError(f"corrupt audit state: {e}") from e


def decision(spent: float, est: float, budget: float) -> Verdict:
    if spent >= budget * SOFT_LIMIT:
        return Verdict.STOP
    return Verdict.SKIP if spent + est > budget else Verdict.RUN


def next_unit(st: AuditState, est: Mapping[str, float]) -> tuple[Verdict, str]:
    """Pick the first pending unit that fits the budget, or say why none can run."""
    pending = st.pending()
    if not pending:
        return Verdict.DONE, ""
    for unit in pending:
        verdict = decision(st.spent, est[unit], st.budget.amount)
        if verdict is not Verdict.SKIP:
            return verdict, unit if verdict is Verdict.RUN else ""
    return Verdict.EXHAUSTED, ""
