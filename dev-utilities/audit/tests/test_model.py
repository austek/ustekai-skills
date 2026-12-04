import pytest
from auditlib import model
from auditlib.budget import Budget, BudgetUnit
from auditlib.errors import StateError
from auditlib.model import UnitStatus


def test_decision():
    assert model.decision(spent=0, est=10, budget=100) == "run"
    assert model.decision(spent=95, est=1, budget=100) == "stop"
    assert model.decision(spent=50, est=60, budget=100) == "skip"


def state(spent=0, budget=100, units=None):
    units = units or {"a": UnitStatus.PENDING, "b": UnitStatus.PENDING}
    return model.AuditState(budget=Budget(BudgetUnit.TOKENS, budget), spent=spent, units=units)


def test_next_unit_skips_oversized_then_runs_smaller():
    assert model.next_unit(state(), {"a": 500, "b": 50}) == ("run", "b")


def test_next_unit_exhausted_when_nothing_fits():
    assert model.next_unit(state(), {"a": 500, "b": 600}) == ("exhausted", "")


def test_next_unit_stops_at_soft_limit():
    assert model.next_unit(state(spent=95), {"a": 1, "b": 1}) == ("stop", "")


def test_next_unit_done_when_nothing_pending():
    st = state(units={"a": UnitStatus.DONE})
    assert model.next_unit(st, {"a": 1}) == ("done", "")


def test_state_survives_a_json_round_trip():
    st = model.AuditState(
        budget=Budget(BudgetUnit.USD, 5.0),
        unit_per_token=0.5,
        units={"z": UnitStatus.DONE, "a": UnitStatus.PENDING},
        meta={"z": model.UnitMeta(("z/x.py",), 10, 3, True)},
        lanes=("deps",),
        forwarded={"code-review": "high"},
        ratios=(1.5,),
    )
    assert model.from_json(st.to_json()) == st


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"spent": 0, "units": {}},
        {"budget": {"unit": "gold", "amount": 1}, "spent": 0, "units": {}},
        {"budget": {"unit": "tokens", "amount": 1}, "spent": 0, "units": {"a": "lost"}},
    ],
)
def test_corrupt_state_is_a_state_error(data):
    with pytest.raises(StateError):
        model.from_json(data)


def test_mark_lane_records_each_lane_once():
    st = state().mark_lane("deps", 2).mark_lane("deps", 3)
    assert st.lanes_done == ("deps",) and st.spent == 5


@pytest.mark.parametrize("field, value", [
    ("spent", "0"),
    ("spent", None),
    ("spent", float("nan")),
    ("spent", float("inf")),
    ("spent", -1),
    ("unit_per_token", "1"),
    ("unit_per_token", True),
    ("unit_per_token", float("inf")),
    ("unit_per_token", 0),
])
def test_non_numeric_saved_spend_is_a_state_error(field, value):
    data = {**state().to_json(), field: value}
    with pytest.raises(StateError):
        model.from_json(data)


def test_zero_saved_spend_round_trips():
    st = state(spent=0)
    assert model.from_json(st.to_json()) == st
