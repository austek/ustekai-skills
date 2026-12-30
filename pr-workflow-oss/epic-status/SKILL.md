---
name: epic-status
description: >-
  Use when asked where an epic stands, what is next, what is blocked, what is in progress, in which order to merge
  its pull requests, or for a standup, on an epic whose sub-issues sit in one repo or in many.
argument-hint: "<owner/repo#epic> [standup] [--html]"
---

# Epic status

Reads an epic's state from GitHub and reports it. It changes nothing on GitHub. The one file it writes is the page
asked for with `--html` (§4).

The state is the sub-issue tree, the "blocked by" links, assignees and linked pull requests. Do not read a local
plan file for status, and do not rebuild the lists by hand: run the script.

Requirements: `python3` and an authenticated `gh`.

## 1. Read

1. `python3 ../scripts/next_issue_queue.py '<owner>/<repo>#<epic>'` (path relative to this skill's directory). It
   walks nested epics and prints `ready`, `untriaged`, `claimed` and `waiting`, each entry with its reason. If it
   fails, report the error and stop.
2. Progress and closed work:

```bash
gh api graphql -F owner=<owner> -F name=<repo> -F number=<epic> -f query='
query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name){issue(number:$number){
  title state subIssuesSummary{total completed percentCompleted}
  subIssues(first:100){nodes{number title closedAt repository{nameWithOwner} subIssuesSummary{total}}}}}}'
```

   Run the same query for each child whose `subIssuesSummary.total` is above 0, so closed work in nested epics is
   read too.
3. For each open entry, read its linked PRs with `gh issue view <url> --json closedByPullRequestsReferences`,
   because a blocker hides the PR in the queue's reason. For each PR, read
   `gh pr view <number> -R <owner>/<repo> --json number,title,state,isDraft,mergeable,reviewDecision,statusCheckRollup,url`
   and keep it when `state` is `OPEN`.

## 2. Report

Lead with one line: `<epic title>: <completed> of <total> closed (<percent>%)`. Then the tables that have rows.
Group rows by repo when the epic spans more than one.

| Table | Rows | Columns |
|---|---|---|
| Can start now | `ready`, and `untriaged` leaves with no blocker | issue · title · priority |
| In progress | `claimed`, and `waiting` with an open PR | issue · who · PR · checks · review |
| Blocked | `waiting` with `blocked by` or a `blocked` label | issue · blocked by · state of the blocker |
| Waits on a person | `waiting` with a triage verdict other than workable | issue · verdict |
| Nested epics | `waiting` with `has open sub-issues` | issue · title |

**Merge order.** When more than one PR is open, list them in dependency order: a PR whose issue blocks another
issue comes before that issue's PR. Name the PRs that are green and unblocked first. Each repo's CI is the gate;
this skill never merges.

**Drift.** Report these as one line each:

- An issue assigned for more than 7 days with no linked PR.
- An issue whose blockers are all closed but which still carries a `blocked` label.
- A nested epic whose sub-issues are all closed and which is still open.
- More than 100 sub-issues under one parent: the lists above are incomplete.

## 3. Standup

With `standup`, lead with three lists before the tables: closed since the previous working day (from `closedAt`),
in progress today, and blockers that need a person. Use `date -u` for the cut-off. Never guess a date.

End with one line that starts with `Next:`.

| State | Next step |
|---|---|
| Issues can start | `/epic-run <owner>/<repo>#<epic>` |
| PRs are open and green | read the diffs, then merge in the order listed |
| PRs are open and red | `/land-pr-oss <pr>` for the first one in merge order |
| Everything waits on a person | who to ask, and the question to send |
| All sub-issues closed | close the epic |

## 4. HTML page

With `--html`, keep the chat report and also call the `dev-utilities:to-html` skill: title `Epic <owner>/<repo>#<epic>`,
the same lists and tables plus a diagram of which issue blocks which, written to
`${TO_HTML_DIR:-$HOME/notes/html}/<YYYY-MM-DD>-epic-<repo>-<epic>.html`. Escape issue and PR titles. When the skill is
not installed, say so and keep the chat report only.
