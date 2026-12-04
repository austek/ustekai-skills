from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from auditlib.errors import BudgetError

__all__ = ["Budget", "BudgetError", "BudgetUnit", "detect_account", "parse_budget", "resolve_budget", "saved_number"]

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
            return cls(BudgetUnit(data["unit"]), saved_number(data["amount"], "budget amount"))
        except (KeyError, TypeError, ValueError) as e:
            raise BudgetError(f"bad budget: {data!r}") from e

    def unit_per_token(self, config: Mapping) -> float:
        """Budget units one token costs; USD budgets need ``usd_per_mtok`` in the config."""
        if self.unit is BudgetUnit.TOKENS:
            return 1.0
        price = _config_number(config, "usd_per_mtok", 0)
        if not price:
            raise BudgetError(
                "USD budgets need usd_per_mtok (blended USD per million tokens) in ~/.config/audit/config.json"
            )
        return price / 1_000_000

    def mismatches(self, account: str) -> bool:
        return self.unit is BudgetUnit.USD and account == "subscription"


def saved_number(value: object, what: str, *, zero_ok: bool = False) -> float:
    """Return ``value`` if it is a finite int or float above zero (or zero when ``zero_ok``); else raise ``BudgetError``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BudgetError(f"{what} must be a number, not {value!r}")
    return _bounded(value, what, zero_ok=zero_ok)


def _bounded(value: float, what: str, *, zero_ok: bool = False) -> float:
    if _finite(value) and (value > 0 or (zero_ok and value == 0)):
        return value
    raise BudgetError(f"{what} must be a finite {'non-negative' if zero_ok else 'positive'} number, not {value!r}")


def _finite(value: float) -> bool:
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _config_number(config: Mapping, key: str, default: float) -> float:
    if key not in config:
        return default
    what = f"{key} in ~/.config/audit/config.json"
    value = config[key]
    if isinstance(value, bool):
        raise BudgetError(f"{what} must be a number, not {value!r}")
    try:
        return _bounded(float(value), what)
    except (TypeError, ValueError, OverflowError) as e:
        raise BudgetError(f"{what} must be a number, not {value!r}") from e


def _tokens(amount: float) -> Budget:
    whole = int(_bounded(amount, "token budget", zero_ok=True))
    return Budget(BudgetUnit.TOKENS, _bounded(whole, "token budget"))


def detect_account(env: Mapping) -> str:
    return "enterprise" if any(env.get(k) for k in _ENTERPRISE_ENV) else "subscription"


def _usd(rest: str) -> Budget:
    try:
        return Budget(BudgetUnit.USD, _bounded(float(rest), "usd budget"))
    except ValueError as e:
        raise BudgetError(f"unparseable usd budget: ${rest}") from e


def _percent(number: str, ceiling: float | None) -> Budget:
    if not ceiling:
        raise BudgetError("percent budgets need plan_ceiling_tokens in ~/.config/audit/config.json")
    try:
        return _tokens(ceiling * _bounded(float(number), "percent budget") / 100)
    except ValueError as e:
        raise BudgetError(f"unparseable percent budget: {number}%") from e


def parse_budget(text: str, ceiling: float | None = None) -> Budget:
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
    ceiling = _config_number(config, "plan_ceiling_tokens", 0)
    if arg:
        return parse_budget(arg, ceiling)
    if account == "enterprise":
        return Budget(BudgetUnit.USD, _config_number(config, "default_usd", DEFAULT_USD))
    if not ceiling:
        return _tokens(DEFAULT_TOKENS)
    return parse_budget(DEFAULT_PERCENT, ceiling)
