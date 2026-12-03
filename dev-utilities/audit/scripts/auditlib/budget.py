from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from auditlib.errors import BudgetError

__all__ = ["Budget", "BudgetError", "BudgetUnit", "detect_account", "parse_budget", "resolve_budget"]

_SUFFIX = {"k": 1_000, "m": 1_000_000, "": 1}
_ENTERPRISE_ENV = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
)
DEFAULT_PERCENT = "25%"
DEFAULT_TOKENS = 2_000_000
DEFAULT_USD = 5.0


class BudgetUnit(str, Enum):
    TOKENS = "tokens"
    USD = "usd"


@dataclass(frozen=True)
class Budget:
    unit: BudgetUnit
    amount: float

    def to_json(self) -> dict:
        return {"unit": self.unit.value, "amount": self.amount}

    @classmethod
    def from_json(cls, data: Mapping) -> Budget:
        try:
            return cls(BudgetUnit(data["unit"]), data["amount"])
        except (KeyError, TypeError, ValueError) as e:
            raise BudgetError(f"bad budget: {data!r}") from e

    def unit_per_token(self, config: Mapping) -> float:
        """Budget units one token costs; USD budgets need ``usd_per_mtok`` in the config."""
        if self.unit is BudgetUnit.TOKENS:
            return 1.0
        price = config.get("usd_per_mtok")
        if not price:
            raise BudgetError(
                "USD budgets need usd_per_mtok (blended USD per million tokens) in ~/.config/audit/config.json"
            )
        return float(price) / 1_000_000

    def mismatches(self, account: str) -> bool:
        return self.unit is BudgetUnit.USD and account == "subscription"


def _tokens(amount: float) -> Budget:
    return Budget(BudgetUnit.TOKENS, int(amount))


def detect_account(env: Mapping) -> str:
    return "enterprise" if any(env.get(k) for k in _ENTERPRISE_ENV) else "subscription"


def _usd(rest: str) -> Budget:
    try:
        return Budget(BudgetUnit.USD, float(rest))
    except ValueError as e:
        raise BudgetError(f"unparseable usd budget: ${rest}") from e


def _percent(number: str, ceiling: int | None) -> Budget:
    if not ceiling:
        raise BudgetError("percent budgets need plan_ceiling_tokens in ~/.config/audit/config.json")
    try:
        return _tokens(ceiling * float(number) / 100)
    except ValueError as e:
        raise BudgetError(f"unparseable percent budget: {number}%") from e


def parse_budget(text: str, ceiling: int | None = None) -> Budget:
    t = text.strip().lower()
    if t.startswith("$"):
        return _usd(t[1:])
    if t.endswith("%"):
        return _percent(t[:-1], ceiling)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([km]?)", t)
    if not m:
        raise BudgetError(f"unparseable budget: {text!r}")
    return _tokens(float(m[1]) * _SUFFIX[m[2]])


def resolve_budget(arg: str, account: str, config: Mapping) -> Budget:
    if arg:
        return parse_budget(arg, config.get("plan_ceiling_tokens"))
    if account == "enterprise":
        return Budget(BudgetUnit.USD, float(config.get("default_usd", DEFAULT_USD)))
    ceiling = config.get("plan_ceiling_tokens")
    if not ceiling:
        return _tokens(DEFAULT_TOKENS)
    return parse_budget(DEFAULT_PERCENT, ceiling)
