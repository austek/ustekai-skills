#!/usr/bin/env python3
"""Print the issue queue of a repo, or of a parent issue's sub-issue tree, as JSON."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable, Iterator
from typing import NamedTuple

SOURCE = re.compile(r"([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9._-]+)(?:#(\d+))?")
MILESTONE = re.compile(r"\bM(\d+)\b")
PRIORITY = re.compile(r"priority/(p\d)")
UNRANKED = sys.maxsize
BUCKETS = ("ready", "untriaged", "claimed", "waiting")
LIMITED = frozenset({"ready", "untriaged", "waiting"})
INVITATIONS = frozenset({"good first issue", "help wanted"})
CONNECTIONS = ("labels", "assignees", "blockedBy", "closedByPullRequestsReferences")
VERDICTS = frozenset(f"triage/{name}" for name in ("auto", "owner", "verify", "not-code"))

ISSUE_FIELDS = """
number title state
repository { nameWithOwner }
labels(first: 50) { pageInfo { hasNextPage } nodes { name } }
assignees(first: 10) { pageInfo { hasNextPage } nodes { login } }
milestone { title }
blockedBy(first: 50) { pageInfo { hasNextPage } nodes { number state repository { nameWithOwner } } }
issueDependenciesSummary { blocking }
closedByPullRequestsReferences(first: 20, includeClosedPrs: false) {
  pageInfo { hasNextPage } nodes { number state repository { nameWithOwner } }
}
subIssuesSummary { total completed }
"""
PAGE = "pageInfo { hasNextPage endCursor } nodes { " + ISSUE_FIELDS + " }"
REPO_QUERY = (
    "query($owner: String!, $name: String!, $after: String) {"
    " repository(owner: $owner, name: $name) {"
    " issues(states: OPEN, first: 100, after: $after) { " + PAGE + " } } }"
)
SUB_ISSUES_QUERY = (
    "query($owner: String!, $name: String!, $number: Int!, $after: String) {"
    " repository(owner: $owner, name: $name) {"
    " issue(number: $number) { subIssues(first: 50, after: $after) { " + PAGE + " } } } }"
)

Graphql = Callable[[str, dict], dict]


class QueueError(Exception):
    pass


class Issue(NamedTuple):
    repo: str
    number: int
    title: str
    is_open: bool
    labels: frozenset[str]
    assignees: tuple[str, ...]
    milestone: str | None
    blockers: tuple[str, ...]
    unblocks: int
    open_prs: tuple[str, ...]
    sub_issues: int
    open_sub_issues: int
    unreadable: str | None = None


def _nodes(node: dict, field: str) -> list[dict]:
    connection = node[field]
    if connection["pageInfo"]["hasNextPage"]:
        raise QueueError(f"#{node['number']}: more {field} than one page holds")
    return connection["nodes"]


def _open_refs(node: dict, field: str) -> tuple[str, ...]:
    return tuple(
        f"{ref['repository']['nameWithOwner']}#{ref['number']}"
        for ref in _nodes(node, field)
        if ref["state"] == "OPEN"
    )


def parse_issue(node: dict) -> Issue:
    return Issue(
        repo=node["repository"]["nameWithOwner"],
        number=node["number"],
        title=node["title"],
        is_open=node["state"] == "OPEN",
        labels=frozenset(label["name"] for label in _nodes(node, "labels")),
        assignees=tuple(user["login"] for user in _nodes(node, "assignees")),
        milestone=(node["milestone"] or {}).get("title"),
        blockers=_open_refs(node, "blockedBy"),
        unblocks=node["issueDependenciesSummary"]["blocking"],
        open_prs=_open_refs(node, "closedByPullRequestsReferences"),
        sub_issues=node["subIssuesSummary"]["total"],
        open_sub_issues=node["subIssuesSummary"]["total"] - node["subIssuesSummary"]["completed"],
    )


def _read_issue(node: dict) -> Issue:
    cut = [field for field in CONNECTIONS if node[field]["pageInfo"]["hasNextPage"]]
    if not cut:
        return parse_issue(node)
    emptied = {field: {"pageInfo": {"hasNextPage": False}, "nodes": []} for field in cut}
    reason = f"#{node['number']}: more {cut[0]} than one page holds"
    return parse_issue({**node, **emptied})._replace(unreadable=reason)


def _verdicts(issue: Issue) -> list[str]:
    return sorted(issue.labels & VERDICTS)


def _holds(issue: Issue) -> Iterator[str]:
    if len(_verdicts(issue)) > 1:
        yield "more than one triage label"
    yield from (label for label in ("blocked", "status/batched") if label in issue.labels)
    yield from (f"blocked by {ref}" for ref in issue.blockers)
    yield from (f"open PR {ref}" for ref in issue.open_prs)


def classify(issue: Issue) -> tuple[str, str]:
    if issue.unreadable:
        return "waiting", issue.unreadable
    if issue.sub_issues:
        return "waiting", "has open sub-issues" if issue.open_sub_issues else "all sub-issues closed"
    hold =next(_holds(issue), None)
    if hold:
        return "waiting", "blocked label" if hold == "blocked" else hold
    if issue.assignees:
        return "claimed", f"assigned to {', '.join(issue.assignees)}"
    verdicts = _verdicts(issue)
    if not verdicts:
        return "untriaged", "no triage label"
    return ("ready" if verdicts == ["triage/auto"] else "waiting"), verdicts[0]


def _priority(issue: Issue) -> str | None:
    matches = (PRIORITY.fullmatch(label) for label in issue.labels)
    return min((match[1] for match in matches if match), default=None)


def _invited(issue: Issue) -> bool:
    return any(label.lower().replace("-", " ") in INVITATIONS for label in issue.labels)


def _order(issue: Issue, invited_first: bool) -> tuple:
    step = MILESTONE.search(issue.milestone or "")
    priority = _priority(issue)
    return (
        int(step[1]) if step else UNRANKED,
        int(priority[1:]) if priority else UNRANKED,
        not (invited_first and _invited(issue)),
        -issue.unblocks,
        issue.number,
        issue.repo,
    )


def _entry(issue: Issue, reason: str) -> dict:
    return {
        "issue": f"{issue.repo}#{issue.number}",
        "title": issue.title,
        "priority": _priority(issue),
        "milestone": issue.milestone,
        "reason": reason,
    }


def build_queue(issues: list[Issue], invited_first: bool = False) -> dict[str, list[dict]]:
    queue: dict[str, list[dict]] = {bucket: [] for bucket in BUCKETS}
    for issue in sorted(issues, key=lambda issue: _order(issue, invited_first)):
        if issue.is_open:
            bucket, reason = classify(issue)
            queue[bucket].append(_entry(issue, reason))
    return queue


def limit_queue(queue: dict[str, list[dict]], limit: int) -> dict:
    kept = {bucket: found[:limit] if bucket in LIMITED else found for bucket, found in queue.items()}
    omitted = {bucket: len(queue[bucket]) - len(kept[bucket]) for bucket in queue}
    return {**kept, "omitted": {bucket: count for bucket, count in omitted.items() if count}}


def _pages(graphql: Graphql, query: str, variables: dict, path: tuple[str, ...]) -> Iterator[dict]:
    after = None
    while True:
        data = graphql(query, {**variables, "after": after} if after else variables)
        for key in path:
            data = data[key]
        yield from data["nodes"]
        if not data["pageInfo"]["hasNextPage"]:
            return
        after = data["pageInfo"]["endCursor"]


def _tree(graphql: Graphql, repo: str, number: int) -> Iterator[Issue]:
    owner, name = repo.split("/")
    variables = {"owner": owner, "name": name, "number": number}
    for node in _pages(graphql, SUB_ISSUES_QUERY, variables, ("repository", "issue", "subIssues")):
        issue = _read_issue(node)
        yield issue
        if issue.sub_issues:
            yield from _tree(graphql, issue.repo, issue.number)


def fetch(source: str, graphql: Graphql) -> list[Issue]:
    match = SOURCE.fullmatch(source)
    if not match:
        raise QueueError(f"expected owner/repo or owner/repo#issue, got {source!r}")
    owner, name, parent = match.groups()
    if parent:
        return list(_tree(graphql, f"{owner}/{name}", int(parent)))
    variables = {"owner": owner, "name": name}
    return [_read_issue(node) for node in _pages(graphql, REPO_QUERY, variables, ("repository", "issues"))]


def gh_graphql(query: str, variables: dict, run: Callable = subprocess.run) -> dict:
    argv = ["gh", "api", "graphql", "-f", f"query={query}"]
    for key, value in variables.items():
        argv += ["-F" if isinstance(value, int) else "-f", f"{key}={value}"]
    result = run(argv, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise QueueError(f"gh api graphql failed: {result.stderr.strip()}")
    return json.loads(result.stdout)["data"]


def _positive(text: str) -> int:
    if not text.isdecimal() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"expected a number above 0, got {text!r}")
    return int(text)


def _arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="owner/repo, or owner/repo#issue for a sub-issue tree")
    parser.add_argument("--limit", type=_positive, help="entries per list, except claimed")
    parser.add_argument("--invited-first", action="store_true", help="break ties toward good first issue and help wanted")
    return parser.parse_args(argv)


def main(argv: list[str], graphql: Graphql = gh_graphql) -> int:
    args = _arguments(argv)
    try:
        queue = build_queue(fetch(args.source, graphql), args.invited_first)
    except QueueError as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(limit_queue(queue, args.limit) if args.limit else queue, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
