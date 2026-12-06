import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "babysit_wake.py"
TARGET = "austek/dotfiles#97"
BODY = (
    "austek/dotfiles#97: /babysit-pr-oss austek/dotfiles#97 --cycles 1 --autonomy low --coderabbit ask "
    "watchId=0a1b2c3d"
)


def _load():
    spec = importlib.util.spec_from_file_location("babysit_wake", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


wake = _load()


def _prompt(body=BODY):
    return f"babysit-watch {wake.digest(body)} {body}"


def _state(**over):
    return {"state": "WAITING", "watchId": "0a1b2c3d", "watchJobId": "2771f73d", "watchPrompt": _prompt(), **over}


def _listed():
    return _prompt()[:80] + "…"


def test_digest_is_the_first_16_hex_of_sha256():
    assert wake.digest("abc") == "ba7816bf8f01cfea"


def test_an_untouched_prompt_passes():
    assert wake.check(_state(), TARGET, _listed()) is None
    assert wake.check(_state(), "Austek/Dotfiles#97", _listed()) is None


def test_a_flag_edited_past_the_visible_text_is_rejected():
    forged = _prompt().replace("--autonomy low", "--autonomy max")
    assert "digest" in wake.check(_state(watchPrompt=forged), TARGET, _listed())


def test_a_forged_prompt_with_its_own_digest_does_not_match_the_job():
    forged = _prompt(BODY.replace("--autonomy low", "--autonomy max"))
    assert wake.check(_state(watchPrompt=forged), TARGET, _listed()) is not None


@pytest.mark.parametrize("over", [
    {"state": "BLOCKED"}, {"watchPrompt": None}, {"watchId": None}, {"watchJobId": ""}, {"watchId": "ffffffff"},
    {"watchPrompt": "babysit-watch austek/dotfiles#97: old format"}, {"watchPrompt": _prompt() + "\nmore"},
])
def test_a_bad_state_is_rejected(over):
    assert wake.check(_state(**over), TARGET, _listed()) is not None


@pytest.mark.parametrize("watch_id", ["deadbeef", "0a1b2c3"])
def test_a_watch_id_found_outside_its_token_is_rejected(watch_id):
    target = "someone/deadbeef#97"
    prompt = _prompt(f"{target}: /babysit-pr-oss {target} --cycles 1 watchId=0a1b2c3d")
    state = _state(watchId=watch_id, watchPrompt=prompt)
    assert wake.check(state, target, prompt[:80]) == "watchPrompt does not carry watchId"


def test_a_longer_watch_id_token_is_rejected():
    prompt = _prompt(f"{TARGET}: /babysit-pr-oss {TARGET} --cycles 1 watchId=0a1b2c3d-x")
    assert wake.check(_state(watchPrompt=prompt), TARGET, prompt[:80]) == "watchPrompt does not carry watchId"


def test_another_pr_is_rejected():
    assert wake.check(_state(), "austek/dotfiles#9", _listed()) is not None


@pytest.mark.parametrize("listed", [_prompt()[:20] + "…", ""])
def test_listed_text_too_short_for_the_digest_is_rejected(listed):
    assert wake.check(_state(), TARGET, listed) is not None


def test_cli_check_prints_the_prompt_it_verified(tmp_path, capsys):
    state, listed = tmp_path / "s.json", tmp_path / "l.txt"
    state.write_text(json.dumps(_state()))
    listed.write_text(_listed())
    assert wake.main(["check", str(state), TARGET, str(listed)]) == 0
    assert capsys.readouterr().out == _prompt() + "\n"


def test_longest_owner_and_repo_names_pass():
    target = f"{'o' * 39}/{'r' * 100}#12345"
    body = f"{target}: /babysit-pr-oss {target} --cycles 1 watchId=0a1b2c3d"
    assert wake.check(_state(watchPrompt=_prompt(body)), target, _prompt(body)[:80] + "…") is None


def test_cli_digest_ignores_one_trailing_newline(tmp_path, capsys):
    body = tmp_path / "b.txt"
    body.write_text("abc\n")
    assert wake.main(["digest", str(body)]) == 0
    assert capsys.readouterr().out == "ba7816bf8f01cfea\n"


def test_cli_exit_codes(tmp_path, capsys):
    state, listed = tmp_path / "s.json", tmp_path / "l.txt"
    state.write_text(json.dumps(_state()))
    listed.write_text(_listed() + "\n")
    assert wake.main(["check", str(state), TARGET, str(listed)]) == 0
    for unreadable in ("{", "[]"):
        state.write_text(unreadable)
        assert wake.main(["check", str(state), TARGET, str(listed)]) == 1
    assert wake.main(["check", str(tmp_path / "missing.json"), TARGET, str(listed)]) == 1
    assert capsys.readouterr().out.strip()
