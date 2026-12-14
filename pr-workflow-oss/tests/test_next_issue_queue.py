import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "next_issue_queue.py"


def _load():
    spec = importlib.util.spec_from_file_location("next_issue_queue", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


queue = _load()


def _conn(nodes, more=False):
    return {"nodes": nodes, "pageInfo": {"hasNextPage": more, "endCursor": "next" if more else None}}


def _ref(number, state="OPEN", repo="o/r"):
    return {"number": number, "state": state, "repository": {"nameWithOwner": repo}}


def _issue(number, *labels, repo="o/r", **over):
    return {
        "number": number, "title": f"t{number}", "state": "OPEN", "repository": {"nameWithOwner": repo},
        "labels": _conn([{"name": name} for name in labels]), "assignees": _conn([]), "milestone": None,
        "blockedBy": _conn([]), "issueDependenciesSummary": {"blocking": 0},
        "closedByPullRequestsReferences": _conn([]), "subIssuesSummary": {"total": 0, "completed": 0}, **over,
    }


def _build(*nodes):
    return queue.build_queue([queue.parse_issue(node) for node in nodes])


def _names(result, bucket):
    return [entry["issue"] for entry in result[bucket]]


def test_an_auto_issue_with_nothing_in_the_way_is_ready():
    result = _build(_issue(1, "triage/auto", "priority/p1"))
    assert result["ready"] == [
        {"issue": "o/r#1", "title": "t1", "priority": "p1", "milestone": None, "reason": "triage/auto"}
    ]


@pytest.mark.parametrize(
    ("node", "bucket", "reason"),
    [
        (_issue(1), "untriaged", "no triage label"),
        (_issue(1, "triage/owner"), "waiting", "triage/owner"),
        (_issue(1, "triage/auto", "triage/verify"), "waiting", "more than one triage label"),
        (_issue(1, "triage/auto", "blocked"), "waiting", "blocked label"),
        (_issue(1, "triage/auto", "status/batched"), "waiting", "status/batched"),
        (_issue(1, "triage/auto", blockedBy=_conn([_ref(7, repo="o/other")])), "waiting", "blocked by o/other#7"),
        (_issue(1, "triage/auto", closedByPullRequestsReferences=_conn([_ref(9)])), "waiting", "open PR o/r#9"),
        (_issue(1, "triage/auto", assignees=_conn([{"login": "sam"}])), "claimed", "assigned to sam"),
        (_issue(1, "triage/auto", "status/batched", assignees=_conn([{"login": "sam"}])), "waiting", "status/batched"),
    ],
)
def test_an_issue_that_is_not_ready_says_why(node, bucket, reason):
    result = _build(node)
    assert result["ready"] == []
    assert [entry["reason"] for entry in result[bucket]] == [reason]


def test_closed_blockers_and_closed_prs_do_not_hold_an_issue():
    node = _issue(
        1, "triage/auto",
        blockedBy=_conn([_ref(7, state="CLOSED")]),
        closedByPullRequestsReferences=_conn([_ref(9, state="CLOSED")]),
    )
    assert _names(_build(node), "ready") == ["o/r#1"]


def test_closed_issues_are_left_out():
    result = _build(_issue(1, "triage/auto", state="CLOSED"))
    assert result == {"ready": [], "untriaged": [], "claimed": [], "waiting": []}


@pytest.mark.parametrize(("completed", "reason"), [(1, "has open sub-issues"), (3, "all sub-issues closed")])
def test_a_parent_is_never_workable_but_stays_visible(completed, reason):
    result = _build(_issue(2, "triage/auto", subIssuesSummary={"total": 3, "completed": completed}))
    assert result["ready"] == []
    assert [entry["reason"] for entry in result["waiting"]] == [reason]


@pytest.mark.parametrize(
    ("labels", "bucket"),
    [(("triage/accepted",), "untriaged"), (("triage/accepted", "triage/auto"), "ready")],
)
def test_another_projects_triage_labels_are_not_verdicts(labels, bucket):
    assert _names(_build(_issue(1, *labels)), bucket) == ["o/r#1"]


def test_ready_issues_order_by_milestone_then_priority_then_unblocked_then_number():
    later = {"title": "v M10: later"}
    sooner = {"title": "v M2: sooner"}
    result = _build(
        _issue(1, "triage/auto", "priority/p0"),
        _issue(2, "triage/auto", "priority/p0", milestone=later),
        _issue(3, "triage/auto", "priority/p1", milestone=sooner),
        _issue(4, "triage/auto", "priority/p0", milestone=sooner),
        _issue(5, "triage/auto", "priority/p1", milestone=sooner, issueDependenciesSummary={"blocking": 2}),
        _issue(6, "triage/auto", "priority/p1", milestone=sooner),
    )
    assert _names(result, "ready") == ["o/r#4", "o/r#5", "o/r#3", "o/r#6", "o/r#2", "o/r#1"]


@pytest.mark.parametrize("field", ["labels", "blockedBy", "closedByPullRequestsReferences"])
def test_a_truncated_list_is_an_error_rather_than_a_guess(field):
    with pytest.raises(queue.QueueError, match=field):
        queue.parse_issue(_issue(1, **{field: _conn([], more=True)}))


def test_a_repo_source_reads_every_page():
    pages = [
        {"repository": {"issues": _conn([_issue(1)], more=True)}},
        {"repository": {"issues": _conn([_issue(2)])}},
    ]
    seen = []

    def graphql(query, variables):
        seen.append(variables)
        return pages[len(seen) - 1]

    issues = queue.fetch("o/r", graphql)
    assert [issue.number for issue in issues] == [1, 2]
    assert seen == [{"owner": "o", "name": "r"}, {"owner": "o", "name": "r", "after": "next"}]


def test_a_parent_source_walks_the_sub_issue_tree_across_repos():
    epic = _issue(3, repo="o/r", subIssuesSummary={"total": 1, "completed": 0})
    story = _issue(4, repo="o/app")
    trees = {("r", 42): [epic], ("r", 3): [story]}

    def graphql(query, variables):
        return {"repository": {"issue": {"subIssues": _conn(trees[variables["name"], variables["number"]])}}}

    issues = queue.fetch("o/r#42", graphql)
    assert [(issue.repo, issue.number) for issue in issues] == [("o/r", 3), ("o/app", 4)]


@pytest.mark.parametrize("source", ["", "repo", "o/r#", "o/r#x", "o/r extra"])
def test_a_malformed_source_is_an_error(source):
    with pytest.raises(queue.QueueError, match="owner/repo"):
        queue.fetch(source, lambda query, variables: {})


def test_gh_graphql_returns_the_data_and_types_the_variables():
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=0, stdout=json.dumps({"data": {"ok": 1}}), stderr="")

    assert queue.gh_graphql("query{}", {"owner": "o", "number": 42}, run) == {"ok": 1}
    assert calls == [["gh", "api", "graphql", "-f", "query=query{}", "-f", "owner=o", "-F", "number=42"]]


def test_a_failed_gh_call_is_an_error():
    def run(argv, **kwargs):
        return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 401")

    with pytest.raises(queue.QueueError, match="HTTP 401"):
        queue.gh_graphql("query{}", {}, run)


def test_main_prints_the_queue_as_json(capsys):
    def graphql(query, variables):
        return {"repository": {"issues": _conn([_issue(1, "triage/auto")])}}

    assert queue.main(["o/r"], graphql) == 0
    assert _names(json.loads(capsys.readouterr().out), "ready") == ["o/r#1"]


def test_main_reports_an_error_and_fails(capsys):
    assert queue.main(["nope"], lambda query, variables: {}) == 1
    assert "owner/repo" in capsys.readouterr().err


def _repo_of(*nodes):
    return lambda query, variables: {"repository": {"issues": _conn(list(nodes))}}


@pytest.mark.parametrize("field", ["labels", "assignees", "blockedBy", "closedByPullRequestsReferences"])
def test_one_oversized_issue_waits_and_the_rest_of_the_queue_is_built(field):
    graphql = _repo_of(_issue(1, **{field: _conn([], more=True)}), _issue(2, "triage/auto"))
    result = queue.build_queue(queue.fetch("o/r", graphql))
    assert _names(result, "ready") == ["o/r#2"]
    assert [entry["reason"] for entry in result["waiting"]] == [f"#1: more {field} than one page holds"]


def test_an_oversized_parent_still_has_its_sub_issues_read():
    epic = _issue(3, labels=_conn([], more=True), subIssuesSummary={"total": 1, "completed": 0})
    trees = {42: [epic], 3: [_issue(4)]}

    def graphql(query, variables):
        return {"repository": {"issue": {"subIssues": _conn(trees[variables["number"]])}}}

    assert [issue.number for issue in queue.fetch("o/r#42", graphql)] == [3, 4]


def test_an_oversized_issue_keeps_the_fields_that_fit():
    node = _issue(1, "priority/p1", milestone={"title": "M2"}, blockedBy=_conn([], more=True))
    result = queue.build_queue(queue.fetch("o/r", _repo_of(node)))
    assert [(entry["priority"], entry["milestone"]) for entry in result["waiting"]] == [("p1", "M2")]


@pytest.mark.parametrize("label", ["good first issue", "Help Wanted", "good-first-issue"])
def test_invited_first_puts_an_invited_issue_ahead_of_one_of_equal_rank(label):
    issues = [queue.parse_issue(node) for node in (_issue(1), _issue(2, label))]
    assert _names(queue.build_queue(issues, invited_first=True), "untriaged") == ["o/r#2", "o/r#1"]
    assert _names(queue.build_queue(issues), "untriaged") == ["o/r#1", "o/r#2"]


def test_priority_outranks_an_invitation():
    nodes = (_issue(1, "help wanted", "priority/p2"), _issue(2, "priority/p1"))
    result = queue.build_queue([queue.parse_issue(node) for node in nodes], invited_first=True)
    assert _names(result, "untriaged") == ["o/r#2", "o/r#1"]


def test_a_limit_cuts_each_list_but_claimed_and_counts_what_it_left_out(capsys):
    held = [_issue(n, assignees=_conn([{"login": "sam"}])) for n in (4, 5, 6)]
    graphql = _repo_of(_issue(1), _issue(2), _issue(3), *held)
    assert queue.main(["o/r", "--limit", "2"], graphql) == 0
    result = json.loads(capsys.readouterr().out)
    assert _names(result, "untriaged") == ["o/r#1", "o/r#2"]
    assert _names(result, "claimed") == ["o/r#4", "o/r#5", "o/r#6"]
    assert result["omitted"] == {"untriaged": 1}


def test_main_passes_invited_first_on(capsys):
    assert queue.main(["o/r", "--invited-first"], _repo_of(_issue(1), _issue(2, "help wanted"))) == 0
    assert _names(json.loads(capsys.readouterr().out), "untriaged") == ["o/r#2", "o/r#1"]


@pytest.mark.parametrize("limit", ["0", "-1", "many"])
def test_a_limit_below_one_is_refused(limit):
    with pytest.raises(SystemExit):
        queue.main(["o/r", "--limit", limit], _repo_of())
