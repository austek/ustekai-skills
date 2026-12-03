import json
import os
import subprocess

import pytest
from auditlib import cron, issues
from test_cli import populate, run, run_env
from test_issues import Result, f, marker


def state_of(root):
    return json.loads((root / ".audit" / "state.json").read_text())


def finding(file):
    return {"rule": "r", "file": file, "anchor": "x", "severity": "high",
            "confidence": 0.9, "effort": "S", "fixable": True, "summary": "s"}


def fake_bin(directory, name, script):
    directory.mkdir(exist_ok=True)
    path = directory / name
    path.write_text("#!/bin/sh\n" + script)
    path.chmod(0o755)
    return path


def test_act_runs_gh_inside_the_audited_repo_not_the_cwd(repo, tmp_path_factory):
    root, git = repo
    populate(root, git)
    run(root, "plan", "--budget", "1M", "--small-repo-bytes", "1")
    scratch = tmp_path_factory.mktemp("scratch")
    src = scratch / "f.json"
    src.write_text(json.dumps([finding("hot/a.js")]))
    run(root, "record", "--unit", "hot", "--spent", "1", "--findings", str(src))
    log = scratch / "gh.cwd"
    fake_bin(scratch / "bin", "gh", f'pwd -P >> {log}\n[ "$1" = api ] || echo \'[]\'\n')
    env = {"HOME": str(scratch), "PATH": f"{scratch / 'bin'}:/usr/bin:/bin"}
    r = run_env(scratch, env, "act", str(root), "--tracker", "github", "--confirm")
    assert r.returncode == 0, r.stderr
    assert set(log.read_text().splitlines()) == {str(root.resolve())}


def auditr_env(tmp_path, files):
    payload = {"files": [{"file": name, "findings": [
        {"rule_id": "A", "severity": "high", "verdict_kind": kind, "line": 1,
         "message": "m", "evidence": "e", "suggestion": None} for kind in ("auto", "candidate")]}
        for name in files], "totals": {}}
    fake_bin(tmp_path / "bin", "auditr", "cat <<'EOF'\n" + json.dumps(payload) + "\nEOF\n")
    return {"HOME": str(tmp_path), "PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin"}


def test_auditr_rescan_clears_findings_of_units_that_are_now_clean(repo, tmp_path_factory):
    root, git = repo
    populate(root, git)
    run(root, "plan", "--budget", "1M", "--small-repo-bytes", "1")
    tools = tmp_path_factory.mktemp("tools")
    run_env(root, auditr_env(tools, ["hot/a.js"]), "auditr")
    run_env(root, auditr_env(tools, []), "auditr")
    assert not (root / ".audit" / "findings" / "auditr+hot.json").exists()
    assert not (root / ".audit" / "auditr" / "hot.json").exists()


def test_fresh_plan_discards_findings_of_the_previous_plan(repo, tmp_path_factory):
    root, git = repo
    populate(root, git)
    run(root, "plan", "--budget", "1M", "--small-repo-bytes", "1")
    tools = tmp_path_factory.mktemp("tools")
    run_env(root, auditr_env(tools, ["hot/a.js"]), "auditr")
    run(root, "plan", "--budget", "1M", "--small-repo-bytes", "1")
    assert list((root / ".audit" / "findings").glob("*.json")) == []
    assert list((root / ".audit" / "auditr").glob("*.json")) == []


class Tracker:
    def __init__(self, filed):
        self.filed = filed

    def __call__(self, cmd, **kw):
        if cmd[1] == "api":
            return Result("\n".join(json.dumps(e) for e in self.filed))
        if cmd[1:3] != ["issue", "list"]:
            return Result("", 0)
        label = cmd[cmd.index("--label") + 1]
        return Result(json.dumps([e for e in self.filed if e["label"] == label]))


def filed(number, state, unit, *fps):
    return {"number": number, "state": state, "label": issues.unit_label(unit),
            "body": " ".join(marker(x) for x in fps)}


def plan_for(filed_issues, groups):
    return issues.plan_actions(groups, issues.GitHub(Tracker(filed_issues)), 10)


def test_finding_already_open_under_another_unit_is_not_filed_again():
    acts = plan_for([filed(1, "OPEN", "src/foo", "a")], {".": [f("src/foo/x.py", "a")]})
    assert [a.kind for a in acts] == ["skip"]


def test_only_unfiled_findings_go_into_the_new_issue():
    acts = plan_for([filed(1, "OPEN", "src/foo", "a")], {".": [f("src/foo/x.py", "a"), f("y.py", "b")]})
    assert acts[0].kind == "create"
    assert marker("b") in acts[0].draft.body and marker("a") not in acts[0].draft.body


def test_finding_dropped_from_a_rewritten_issue_is_filed_under_its_new_unit():
    acts = plan_for([filed(1, "OPEN", ".", "a")], {".": [f("y.py", "b")], "src": [f("src/x.py", "a")]})
    assert [a.kind for a in acts] == ["update", "create"]
    assert marker("a") in acts[1].draft.body


def test_finding_listed_by_an_issue_that_stays_unchanged_is_not_filed_again():
    acts = plan_for([filed(1, "OPEN", ".", "a", "b")], {".": [f("y.py", "b")], "src": [f("src/x.py", "a")]})
    assert [a.kind for a in acts] == ["skip", "skip"]


def test_update_cut_by_the_issue_cap_does_not_duplicate_its_findings():
    tracker = issues.GitHub(Tracker([filed(1, "OPEN", "A", "f")]))
    groups = {"B": [f("b.py", "f")], "A": [f("a.py", "g")]}
    acts = issues.plan_actions(groups, tracker, 1)
    assert [a.kind for a in acts] == ["skip", "update"]


def test_schedule_adds_the_directory_of_node_to_the_cron_path(repo, tmp_path_factory):
    root, _ = repo
    tools = tmp_path_factory.mktemp("tools")
    fake_bin(tools / "npm", "claude", "true\n")
    fake_bin(tools / "nvm", "node", "true\n")
    env = {**os.environ, "PATH": f"{tools / 'npm'}:{tools / 'nvm'}:/usr/bin:/bin"}
    r = run_env(root, env, "schedule", "--cron", "0 3 * * *")
    assert f"PATH={tools / 'nvm'}:{tools / 'npm'}:" in r.stdout


def test_finding_closed_under_another_unit_is_a_regression():
    acts = plan_for([filed(1, "CLOSED", "src/foo", "a")], {".": [f("src/foo/x.py", "a")]})
    assert [a.kind for a in acts] == ["regression"]


def test_resume_converts_spend_when_the_budget_unit_changes(repo, tmp_path_factory):
    root, git = repo
    populate(root, git)
    home = tmp_path_factory.mktemp("home")
    (home / ".config" / "audit").mkdir(parents=True)
    (home / ".config" / "audit" / "config.json").write_text(json.dumps({"usd_per_mtok": 10}))
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    flags = ("plan", "--small-repo-bytes", "1")
    run_env(root, env, *flags, "--budget", "2M")
    run_env(root, env, "record", "--unit", "hot", "--spent", "600000")
    run_env(root, env, *flags, "--budget", "$50", "--resume")
    assert abs(state_of(root)["spent"] - 6.0) < 1e-9
    run_env(root, env, *flags, "--budget", "2M", "--resume")
    assert abs(state_of(root)["spent"] - 600000) < 1e-3


def test_cron_command_runs_with_crons_bare_path_in_a_never_planned_repo(tmp_path):
    claude = fake_bin(tmp_path / "opt", "claude", "echo ran\n")
    target = tmp_path / "repo"
    target.mkdir()
    entry = cron.build_entry("0 3 * * *", str(target), "2M", claude=str(claude))
    command = entry.split(" ", 5)[5].rsplit(" # audit:", 1)[0]
    subprocess.run(["/bin/sh", "-c", command], env={"PATH": "/usr/bin:/bin"}, check=True)
    assert (target / ".audit" / "cron.log").read_text() == "ran\n"


def test_schedule_resolves_claude_from_the_current_path(repo, tmp_path_factory):
    root, _ = repo
    tools = tmp_path_factory.mktemp("tools")
    claude = fake_bin(tools / "bin", "claude", "true\n")
    env = {**os.environ, "PATH": f"{tools / 'bin'}:/usr/bin:/bin"}
    r = run_env(root, env, "schedule", "--cron", "0 3 * * *")
    assert str(claude) in r.stdout


def test_cron_command_keeps_the_crontabs_path(tmp_path):
    claude = fake_bin(tmp_path / "opt", "claude", 'echo "$PATH"\n')
    target = tmp_path / "repo"
    target.mkdir()
    entry = cron.build_entry("0 3 * * *", str(target), "2M", claude=str(claude))
    command = entry.split(" ", 5)[5].rsplit(" # audit:", 1)[0]
    subprocess.run(["/bin/sh", "-c", command], env={"PATH": "/opt/homebrew/bin:/usr/bin:/bin"}, check=True)
    entries = (target / ".audit" / "cron.log").read_text().strip().split(":")
    assert {"/opt/homebrew/bin", "/usr/local/bin"} <= set(entries)


def test_schedule_makes_a_relative_claude_path_absolute(repo):
    root, _ = repo
    claude = fake_bin(root / "bin", "claude", "true\n")
    env = {**os.environ, "PATH": "bin:/usr/bin:/bin"}
    r = run_env(root, env, "schedule", "--cron", "0 3 * * *")
    assert f" {claude} -p " in r.stdout


def test_schedule_install_refuses_when_claude_is_missing(repo, tmp_path_factory):
    root, _ = repo
    tools = tmp_path_factory.mktemp("tools")
    fake_bin(tools / "bin", "crontab", f"echo called >> {tools / 'crontab.log'}\n")
    env = {"HOME": str(tools), "PATH": str(tools / "bin")}
    r = run_env(root, env, "schedule", "--cron", "0 3 * * *", "--install")
    assert r.returncode == 2 and "claude" in r.stderr
    assert not (tools / "crontab.log").exists()


def test_resumed_replan_keeps_findings_until_new_results_arrive(repo, tmp_path_factory):
    root, git = repo
    populate(root, git)
    flags = ("plan", "--budget", "1M", "--small-repo-bytes", "1")
    run(root, *flags)
    src = tmp_path_factory.mktemp("scratch") / "f.json"
    src.write_text(json.dumps([finding("hot/a.js")]))
    run(root, "record", "--unit", "hot", "--spent", "1", "--findings", str(src))
    run(root, "record", "--unit", "cold", "--spent", "1")
    run(root, *flags, "--resume")
    kept = root / ".audit" / "findings" / "hot.json"
    assert kept.exists()
    run(root, "record", "--unit", "cold", "--spent", "1")
    assert not kept.exists()


@pytest.mark.parametrize("command, replacement", [
    (("record", "--unit", "cold"), "not json"),
    (("record", "--unit", "cold"), json.dumps([{"rule": "r"}])),
    (("record-lane", "--lane", "security"), "not json"),
    (("record", "--unit", "cold"), "{}"),
    (("record-lane", "--lane", "security"), '""'),
])
def test_invalid_replacement_findings_keep_the_retained_ones(repo, tmp_path_factory, command, replacement):
    root, git = repo
    populate(root, git)
    flags = ("plan", "--budget", "1M", "--small-repo-bytes", "1", "--lanes", "security")
    run(root, *flags)
    scratch = tmp_path_factory.mktemp("scratch")
    (scratch / "f.json").write_text(json.dumps([finding("hot/a.js")]))
    run(root, "record", "--unit", "hot", "--spent", "1", "--findings", str(scratch / "f.json"))
    run(root, "record", "--unit", "cold", "--spent", "1")
    run(root, "record-lane", "--lane", "security", "--spent", "1")
    run(root, *flags, "--resume")
    assert state_of(root)["previous_findings"]
    (scratch / "bad.json").write_text(replacement)
    r = run(root, *command, "--spent", "1", "--findings", str(scratch / "bad.json"))
    assert r.returncode != 0
    assert (root / ".audit" / "findings" / "hot.json").exists()


def test_filed_issues_survive_unicode_line_separators_in_a_body():
    row = {"number": 1, "state": "open", "body": "x\u0085y " + marker("a")}
    gh = issues.GitHub(lambda cmd, **kw: Result(json.dumps(row, ensure_ascii=False) + "\n"))
    assert gh.filed() == [row]


@pytest.mark.parametrize("unit", ["auditr-hot", "lane-security"])
def test_reserved_prefixes_never_collide_with_a_shard_named_like_them(repo, tmp_path_factory, unit):
    root, git = repo
    (root / unit).mkdir()
    (root / unit / "a.js").write_text("x" * 1000)
    populate(root, git)
    run(root, "plan", "--budget", "1M", "--small-repo-bytes", "1", "--lanes", "security")
    tools = tmp_path_factory.mktemp("tools")
    (tools / "f.json").write_text(json.dumps([finding(f"{unit}/a.js")]))
    run(root, "record", "--unit", unit, "--spent", "1", "--findings", str(tools / "f.json"))
    run_env(root, auditr_env(tools, ["hot/a.js"]), "auditr")
    run(root, "record-lane", "--lane", "security", "--spent", "1", "--findings", str(tools / "f.json"))
    report = run(root, "report")
    assert report.returncode == 0, report.stderr
    assert len(list((root / ".audit" / "findings").glob("*.json"))) == 3
