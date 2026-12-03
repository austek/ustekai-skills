import os

from auditlib import model, state
from auditlib.budget import Budget, BudgetUnit
from auditlib.errors import StateError

BUDGET = Budget(BudgetUnit.TOKENS, 100)


def test_atomic_write_roundtrip_preserves_unit_order(tmp_path):
    path = tmp_path / ".audit" / "state.json"
    state.save(path, model.new_state(["z", "a", "m"], BUDGET))
    assert list(state.load(path).units) == ["z", "a", "m"]


def test_load_missing_is_a_no_plan_error(tmp_path):
    loaded = state.load(tmp_path / "nope.json")
    assert isinstance(loaded, StateError) and "run `plan` first" in str(loaded)


def test_load_corrupt_json_is_a_state_error(tmp_path):
    path = tmp_path / "state.json"
    path.write_text("{broken")
    assert isinstance(state.load(path), StateError)


def test_stale_tmp_file_is_ignored(tmp_path):
    path = tmp_path / "state.json"
    state.save(path, model.new_state(["a"], BUDGET))
    (tmp_path / "state.json.tmp").write_text("{broken")
    assert state.load(path) == model.new_state(["a"], BUDGET)


def test_mark_is_pure_and_accumulates():
    st = model.new_state(["a", "b"], Budget(BudgetUnit.TOKENS, 10))
    st2 = st.mark("a", model.UnitStatus.DONE, 4)
    assert st.spent == 0 and st2.spent == 4
    assert st2.pending() == ["b"]


def test_atomic_write_fsyncs_before_replace(tmp_path, monkeypatch):
    calls = []
    real = os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (calls.append(fd), real(fd))[1])
    state.atomic_write(tmp_path / "s.json", {"a": 1})
    assert calls
