---
name: epic-file
description: >-
  Use when an approved epic plan file must become GitHub issues, or when asked to file an epic, create its
  sub-issues across repos, or link existing issues under an epic with their blockers.
argument-hint: "<plan path> (a plan file written by epic-plan)"
---

# Epic file

One invocation turns an approved plan file into an epic issue, its sub-issues in their repos, and the "blocked by"
links between them. After it, GitHub holds the state and the plan file is a record.

Invoking this skill is the request to prepare the list. Creating and linking need one approval of the full list
(step 4). That approval covers only the issues and links shown. Never close, relabel or reassign an issue, and
never edit the body of an issue this run did not create.

Each repo's instruction files, issue templates and label set win over this skill.

Requirements: an authenticated `gh` 2.108 or later (`gh issue edit --add-sub-issue`, `--add-blocked-by`,
`--parent`), and `python3`.

## 1. Preflight

1. Read the plan. `status` must be `approved`. A `draft` plan goes back to `pr-workflow-oss:epic-plan`. A `filed`
   plan, or one with some `url` fields set, is a rerun: continue, and skip what has a `url`.
2. For each repo in the plan, read `gh repo view <owner>/<repo> --json viewerPermission,hasIssuesEnabled`. Linking
   needs triage rights on both issues. Without them on a repo, say so, and offer to create its issues unlinked
   with a `Part of <epic>` line in the body.
3. Check for a dependency cycle and for a `depends_on` id the plan does not define. Either one stops the run.

## 2. Shape each issue for its repo

- **Template.** Use the repo's issue template: `.github/ISSUE_TEMPLATE/` in the repo, else in the owner's `.github`
  repo. Keep its headings and title prefix. Without a template, the body is: goal, acceptance criteria, out of
  scope.
- **Labels.** Use only labels the repo has (`gh label list -R <owner>/<repo> --json name --limit 200`). Ask before
  creating one.
- **Text.** Issue bodies carry no local paths, no private notes and nothing the plan marks `unverified`.

## 3. Search for duplicates

For each item without `existing`, search open and recently closed issues of the owner:

`gh search issues --owner <owner> --json number,title,state,url,repository --limit 10 -- "<3 to 5 key words>"`

Show each candidate beside its plan item. The user picks: reuse the candidate, or create a new issue. A reused
issue goes in `existing`. Do the same for the epic issue; a reused epic's URL goes in `epic_url`.

## 4. Approval

Show one table: id · repo · title · labels · create or reuse · parent · blocked by. Add the count of issues to
create per repo. For a reused issue that already has another parent, say so in its row: linking it moves it. Then
ask.

## 5. Create

Create in this order, and write each result into the plan file before the next call, so that an interrupted run
creates nothing twice.

1. **Epic.** Skip when `epic_url` is set. Write the body to a file in the scratch directory.
   `gh issue create -R <home> --title "<title>" --body-file <file>` prints the URL. Write it to `epic_url`.
2. **Issues.** For each item with no `url` and no `existing`: write the body file, create the issue in its repo,
   and write the URL to `url`. Use a new body file per issue. Create one at a time.
3. A failed call stops the run. Report what exists and what does not. A rerun continues from the plan file.

## 6. Link

Sub-issues and blockers accept URLs, so they work across repos. Below, `<url>` is an item's `url`, or its
`existing` URL for a reused issue.

- **Parent:** `gh issue edit <epic_url> --add-sub-issue <url>` for each issue with no parent. For an approved
  move, `gh issue edit <url> --parent <epic_url>`.
- **Order:** `gh issue edit <url> --add-blocked-by <blocker url>` for each `depends_on` entry.
- **Initiative:** when the plan belongs to an initiative, `gh issue edit <initiative_url> --add-sub-issue
  <epic_url>`. With `initiative_url` empty, ask whether to create the initiative issue in `<home>`, then write
  its URL to `initiative_url` in every plan file in the same initiative folder.
- **Limits:** GitHub allows 100 sub-issues per parent and 8 levels. A plan above that needs a second epic.
- **Project board:** add the issues to a project only when the user's or the repo's instructions name one, with
  `gh project item-add <number> --owner <owner> --url <url>`.

A link that already exists is not an error. Any other failed link is reported and left for the user.

## 7. Verify and report

1. Run `python3 ../scripts/next_issue_queue.py '<home>#<epic number>'` (path relative to this skill's directory).
   The script lists open issues only. Every open plan issue is among the entries (a reused epic may hold other
   children too), and every open issue with a `depends_on` entry that is still open is in `waiting`. Check each
   `depends_on` link directly with `gh issue view <url> --json blockedBy`, because a `blocked` label hides the link
   in the queue's reason. Check that each plan issue, open or closed, is a sub-issue of the epic with
   `gh issue view <epic> -R <home> --json subIssues`. Report each difference.
2. When step 1 finds no differences, set `status: filed` in the plan. Otherwise set `status: approved` and list the
   differences for the user.
3. Report in five lines at most: the epic URL, issues created and reused per repo, links that failed, and items
   that wait on a person.

End with one line that starts with `Next:`.

| State | Next step |
|---|---|
| Filed, agents can start | `/epic-run <home>#<epic number>` |
| Filed, the first issues need a person | who to ask, and the question to send |
| Stopped part way | the failed call, then `/epic-file <plan path>` again |
| Differences remain | the differences to fix, then `/epic-file <plan path>` again |
