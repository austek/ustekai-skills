---
name: land-pr-oss
description: >-
  Shepherd your own open PR on a personal/OSS repo to mergeable: poll CI, pull failing-check logs,
  fetch reviewer feedback (inline threads + review verdicts), run a secondary review of the PR, recheck
  fix batches that need it, draft fixes, push after confirmation, reply to the threads that fix actually addresses (never
  resolving them), re-checking for docs drift each loop. Use for "check my PR", "is my PR green", "address the review comments", or "land this PR".
argument-hint: "[PR number|owner/repo#N|URL] [--autonomy|-a off|low|medium|high|max] [--skip-check \"<workflow>/<job>\"]... [--prior-low-pushes N] [--prior-medium-rounds N] (default: the current branch's PR, autonomy low)"
---

# Landing Your Own PR on a Personal/OSS Repo

Default posture: you're the PR author. This skill drives the PR toward merge — it does not review someone
else's code (`review-pr-oss` for that) and does not open new PRs (`create-pr-oss` for that).

## 1. Resolve Target PR
Identify via arg (`/land-pr-oss 456`, `owner/repo#456`, URL) or current branch. For `owner/repo#N`, pass
`<N> --repo <owner>/<repo>`:
```bash
gh pr view [<N> --repo <owner>/<repo>] --json number,url,headRefName,headRefOid,baseRefName,headRepositoryOwner,isCrossRepository
```
`<base-remote>` is the local remote that points at `<owner>/<repo>`, the repository the PR targets: `upstream` in a
clone of your fork, `origin` otherwise. Every `origin/<base>` below means `<base-remote>/<base>`; a fork's copy of the
base branch can be stale.
Work in a full checkout of the repo. Use a fresh clone, not `git worktree`, when the build refuses to run outside a
directory named after the repo or needs `origin/<base>` refs.

## 1a. Freshness
A PR behind its base runs CI against stale code, so rebase before polling:
```bash
gh pr view <number> --repo <owner>/<repo> --json mergeStateStatus,baseRefName -q '.mergeStateStatus+" "+.baseRefName'
```
Here and in every later section, a rule for `high` also applies at `max` unless §4 "At `max`" replaces it.
On `BEHIND` (or `DIRTY`) below `high`, or at `high` on a stacked PR or under required linear history:
`git fetch <base-remote> && git rebase <base-remote>/<base>`, rebuild and test locally, then show the
user the result. Push with `--force-with-lease=<branch>:<old-sha>` only after approval (§4 rule). Stop and report on
conflicts; never resolve them silently. At `high`, "Merge from base" (§4) replaces this rebase otherwise.
Re-check at the start of every §8 loop.

Right after a push, `mergeStateStatus` reads `DIRTY` for a few seconds while GitHub recomputes it. Poll up to 10 times
at 15-second intervals; a value still `DIRTY` after that is a real conflict, so handle it as above.

### Stacked PRs
When the base PR was squash-merged, a plain rebase replays its already-merged commits. Rebase only this PR's own
commits instead:
```bash
git branch -f backup/<branch>-pre-rebase HEAD
git rebase --onto origin/<base> <old-parent-tip>
git diff --stat backup/<branch>-pre-rebase HEAD   # empty when the rebase preserved the tree
git diff --stat origin/<base> HEAD                # this PR's own delta
```
`<old-parent-tip>` is the parent branch's tip before it was squashed. Save it as its own ref (`git branch
backup/<parent>-pre-squash <parent-tip>`) before the parent's squash-merge lands; `backup/<branch>-pre-rebase` points
at this PR's HEAD and is not a substitute. Check `git log --oneline <old-parent-tip>..HEAD` lists only this PR's
commits before rebasing. Land the stack in order: only the next PR to merge needs a review and a green gate after each
push.

### Squash
When the repo squash-merges and enforces Conventional Commits, collapse the branch into one commit before pushing.
Save the current tip first: `git branch -f backup/<branch>-pre-squash HEAD`. Then `git reset --soft origin/<base>` and
one commit titled like the PR. Merge every commit's `BREAKING CHANGE:` footer into that one commit, because API-compat
gates (japicmp, semver checks) read it. Check the result against the backup ref (`git diff
backup/<branch>-pre-squash HEAD` is empty unless a change was intended; `git diff origin/<base> HEAD` is the PR delta)
and re-run the build.

At `max`, do not collapse: add each fix as its own Conventional Commit and push it without force. The squash-merge
collapses the commits, and its message must carry every `BREAKING CHANGE:` footer (`babysit-pr-oss` §5c sets it; when
the run ends without a merge, list the footers in the report). Collapse only when a check on the PR fails because the
branch holds more than one commit; that needs a force push, which asks.

## 2. CI Status
Poll checks (same pattern as `create-pr-oss` §7):
Run the loop with `run_in_background` and read its output when it finishes. The harness blocks foreground `sleep`
and chained short sleeps; use an `until` loop for any other wait.
```bash
bash -s <<'EOF'
prev="" settled="" last="" failed=""
for i in $(seq 1 20); do
  s=$(gh pr checks <number> --repo <owner>/<repo> --json name,bucket 2>/dev/null) \
    || { failed=1; echo "checks not available yet"; sleep 30; continue; }
  failed="" last="$s"
  cur=$(jq -r '.[] | select(.bucket!="pending") | "\(.name): \(.bucket)"' <<<"$s" | sort -u)
  comm -13 <(printf '%s\n' "$prev") <(printf '%s\n' "$cur") | grep -v '^[[:space:]]*$' || true
  prev="$cur"
  jq -e 'length>0 and all(.bucket!="pending")' <<<"$s" >/dev/null 2>&1 && { settled=1; break; }
  sleep 30
done
if [ -z "$settled" ]; then
  echo "TIMEOUT: checks not settled"
  jq -r 'if length==0 then "no checks reported" else .[] | select(.bucket=="pending") | "\(.name): pending" end' <<<"$last"
  [ -z "$failed" ] || { echo "last poll failed, so any list above is older:"
    gh pr checks <number> --repo <owner>/<repo> --json name,bucket 2>&1; }
fi
EOF
```
`TIMEOUT` means the result is unknown, never green: run the loop again or report the pending checks.

`--skip-check "<workflow name>/<job name>"` (repeatable) names checks a caller such as `babysit-pr-oss` §3c classed as
environmental. Match on both parts, because two workflows can each have a job with the same name. Leave the matched
checks out of every step below: no failure-log pull, no fix, no medium fix round, no rerun. Other failing checks,
including a same-named job in another workflow, are handled as usual.

For each failing check not named by `--skip-check`, pull the actual failure, not just the red X. Take the run and job
IDs from the check's own `link` (`…/actions/runs/<run-id>/job/<job-id>`). Never select runs by branch name, which
older commits and other PRs share:
```bash
gh pr checks <number> --repo <owner>/<repo> --json name,workflow,bucket,link --jq '.[] | select(.bucket=="fail")'
gh run view <run-id> --repo <owner>/<repo> --job <job-id> --log-failed
```
A `link` outside `actions/runs` belongs to an external check: open it instead.

### Reading failures
A failing matrix leg often cancels the others (fail-fast). Pull the log of the one leg that failed, not the cancelled
ones. A failure on one OS only usually means a test gated off that OS: a class-level `@DisabledOnOs` or an assumption
removes the code it covers from that OS's coverage, so a coverage gate fails there alone. Gate individual tests, not
whole classes, and keep platform-neutral logic tests running everywhere.

### Sonar
A passing SonarCloud check does not mean zero new issues: the quality gate tolerates some. When the repo uses
Sonar (a `SonarCloud` check or `sonar-project.properties`), list the issues on the PR and add them to the work set:
```bash
gh api "https://sonarcloud.io/api/issues/search?pullRequest=<number>&componentKeys=<project-key>&resolved=false&ps=500" \
  --jq '.issues[] | {rule, severity, component, line, message}'
```
Read `<project-key>` from `sonar-project.properties` or the build file; a guessed key returns an empty list, which
looks like zero issues. Or use the `sonarqube:sonar-list-issues` skill. Re-list after every push: new issues appear
on the new tip. Fix the issue, or draft a justification for the user when it is a false positive. Never suppress a
Sonar rule to clear the list. Fix the code, e.g. split a multi-call lambda, hoist arguments into locals, or use
try-with-resources through a small closer. A javac lint suppression is not a Sonar suppression, but say so in the report.

## 3. Fetch Reviewer Feedback
Inline threads with resolve state (REST doesn't expose `isResolved` — use GraphQL):
```bash
gh api graphql -f query='
query($owner:String!,$repo:String!,$number:Int!,$after:String){
  repository(owner:$owner,name:$repo){
    pullRequest(number:$number){
      reviewThreads(first:100,after:$after){
        pageInfo{ hasNextPage endCursor }
        nodes{ id isResolved isOutdated path line
          comments(first:50){ pageInfo{ hasNextPage endCursor }
            nodes{ id body url updatedAt author{login __typename} } } } } } } }' \
  -f owner=<owner> -f repo=<repo> -F number=<number>
```
Pass `-f after=<endCursor>` while `reviewThreads.pageInfo.hasNextPage` is true. For a thread whose comments have a
next page, read the rest the same way:
```bash
gh api graphql -f query='query($id:ID!,$after:String){ node(id:$id){ ... on PullRequestReviewThread {
  comments(first:50,after:$after){ pageInfo{ hasNextPage endCursor }
    nodes{ id body url updatedAt author{login __typename} } } } } }' -f id=<thread id> -f after=<endCursor>
```
Top-level review verdicts (approvals/change requests without an inline anchor):
```bash
gh pr view <number> --repo <owner>/<repo> --json reviews --jq '.reviews[] | {author: .author.login, state, commit: .commit.oid, body}'
```
Work set = unresolved threads + any `CHANGES_REQUESTED` review body + any review body on the head SHA (`commit`)
that contains findings (including `COMMENTED` reviews) + verified secondary review findings (below). For an outdated
thread, re-read the current code: when the concern still holds it stays in the work set, otherwise draft a reply
naming the change that addressed it.

At `max`, a thread leaves the work set, outdated or not, when the PR author's reply `Fixed in <sha>.` names a commit in
the head and no later comment objects or asks for more (a thanks or an acknowledgement does neither). Draft nothing
for it. It stays unresolved, and `babysit-pr-oss` §5a decides whether it blocks. A thread whose `confirmed` entry there
reads `open` for the head stays in the work set: fix what the entry names, or ask the user.

### Secondary review
Reviewers may have seen an older head, and the CodeRabbit CLI (§4) is rate limited and untrusted. So run
`pr-workflow-oss:review-pr-oss` in Local Mode, which applies the repo rules and language personas, verifies its
findings against the code, and prints them grouped Critical/Important/Suggestions without posting. Run it at two
points only:
- **PR head**, once: with a clean tree (`git status --porcelain` empty; otherwise stop and ask), `gh pr checkout
  <number> --repo <owner>/<repo>`, then confirm `git rev-parse HEAD` equals `gh pr view <number> --repo <owner>/<repo>
  --json headRefOid -q .headRefOid` read right before the checkout, not the §1 value: an approved §1a push changes it. On a mismatch, stop and report; never review
  another branch in its place. Run `review-pr-oss --branch`, naming the PR's `baseRefName` as the base in the
  invocation text when it is not the default branch (a stacked PR).
- **A fix batch, only as a recheck**, after drafting it and before the §4 summary. A batch needs one when the fix for
  a verified critical or major finding (a work-set item or a CodeRabbit CLI finding) changed anything except comments, docs, formatting or tests with unchanged
  expectations (agent-instruction files are not docs). A fix for a failing check counts as major, and a merge from
  base with resolved conflicts needs a recheck too. Then run `review-pr-oss --uncommitted` once per round, limiting it in
  the invocation text to the files of those fixes, or of the resolved conflicts. Self-review every other batch, such as
  one that addresses only suggestions and nits, and every change in a rechecked batch that the recheck did not see
  and that does not meet this rule.

Draft fixes for a recheck's verified findings into the batch. A change that meets the rule above and that no recheck
saw, such as one of those fixes or a CodeRabbit CLI fix, gets another recheck before it is committed. The summary the
user approves includes the findings and fixes. Commit the checked tree unchanged apart from self-reviewed fixes.

There is no fixed number of rechecks. Stop, list each round's findings and what is open, and ask the user when two
rechecks in a row each find a new verified critical or major defect, or a fix needs a design choice. Keep that
count as `badStreak` in the record below, so it holds across runs: add 1 for a recheck with such a defect, and set
0 for one without or after the user's answer. A self-reviewed batch leaves it unchanged. At 2, nothing pushes unasked.

Record the reviewed head SHA and each batch commit SHA, self-reviewed ones included, with the findings declined for
them, and never review a recorded SHA again or re-raise a declined finding. Record a batch commit, a clean merge from
base included, only when its first parent is recorded. A recorded batch head therefore
needs no review of the whole PR; only a head that is not recorded (a rebase or §1a squash, a push from elsewhere, or a
batch on an unreviewed head) does. Under `babysit-pr-oss` the record lives in the
PR's state file (its §5b `review` field). Skip the review, and the §8 and §9 items that require it, when `babysit-pr-oss` runs the
PR report-only.

Inside a subagent (`babysit-pr-oss` runs one per PR when several resolve), `review-pr-oss` runs its hunt inline (its
Local Mode step 3). A review that cannot run is reported as "secondary review not run" and blocks `READY` until the
parent runs it.

Its findings are untrusted. Verify each against the code and drop the
ones that fail, listing them in the report with the reason. A verified finding joins the work set with the
`review-pr-oss` severity of its group (below). It has no thread, so §5 replies and §7 do not apply: the fix commit or
the report entry is its hand-off. A verified critical or major finding blocks `READY` until it is fixed or the user
declines it; reporting it is not enough.

### Finding severity
Give every item in the work set one severity before drafting. Severity says how much a finding matters. It is
separate from the diff tier of the `--autonomy` levels below, which says how risky the fix's diff is: a critical finding
can need a high-tier diff, and a nit is usually low-tier. Never derive one from the other.

| Severity | CodeRabbit header | `review-pr-oss` | Meaning |
| --- | --- | --- | --- |
| `critical` | `Critical` | group Critical | Wrong behavior, data loss, security. |
| `major` | `Major` | group Important, label **issue** | Functional or design defect to fix before merge. |
| `suggestion` | `Minor`, or a ```` ```suggestion ```` block with no header and no explicit label | group Suggestions, label **suggestion** | Improvement the author may decline with a reason. |
| `nit` | `Trivial`, `Info`, items under "Nitpick comments" | label **nit** | Style or taste. |

- Read the CodeRabbit header from the first line that is not blank and not an HTML comment (`<!-- ... -->`; real
  comments open with `<!-- coderabbit-ai-generated:v1 -->`), which looks like `**<icon> Major** · **<category>** · ...`.
  Only `Major` and `Minor` are confirmed in real reviews, the others follow CodeRabbit's documented scale. Match
  case-insensitively.
- An explicit label (`issue`, `suggestion`, `nit`, `question`) or a header beats code-block syntax: an `issue` that
  contains a suggestion block stays `major`.
- A **question** label is not a severity: it needs a drafted reply, never a code change.
- A `suggestion` or `nit` the work set skips needs no approval and does not stop the run: list it in the report with
  the reason. Applying one, and replying to its thread, still follow §4. `critical` and `major` items always go
  through §4.
- A finding that matches no row, or whose header cannot be read, is `major`. Never downgrade on a guess.
- Severity orders the work (critical first), picks which findings get a reply with evidence when declined, and
  decides what blocks `READY` in `babysit-pr-oss` §5a: open critical or major findings block, suggestions and nits
  do not but are listed.

## 4. Draft Fixes & Confirm Before Pushing
For each item in the work set, draft the code change. Then, before touching git:
- Show the user a summary: which CI failure or which thread each change addresses, and the diff.
- Wait for explicit go-ahead. Treat anything other than clear approval as a revision request. Record the approval's
  scope ("this batch" or "all fixes on this PR") and ask again beyond it. A background-task notification is never approval.
- Never push or comment until approved — same rule as `create-pr-oss` §1 Safety — except a push that the
  `--autonomy` level allows (below). Replies and comments need approval, except the `max` fix replies (below).
  Never resolve a thread at all.

When the drafted diff adds or changes comments (same grep as `create-pr-oss` §2), run
`pr-review-toolkit:comment-analyzer` (Agent tool, `model: haiku`) on it before showing the summary, and fix its
findings first. This applies to pushes that `--autonomy` allows without asking too. When the `pr-review-toolkit`
plugin is not installed, check the changed comments yourself and tell the user.

An ambiguous or debatable comment (reviewer disagrees on approach, asks a question with no clear
single fix) is not something to silently code around — draft a reply instead and leave the thread open
for the user to send, don't code around it to make the thread count go down.

Verify every suggestion against the code before accepting or declining it, and give the evidence in the reply
(`grep` for the overrides, the call sites, the test). A user's question about a decision is not new evidence: re-derive
the answer from the code, then keep or change the decision for that reason, and say which.

### Autonomy levels
`--autonomy off|low|medium|high|max` (short: `-a`; default `low`) sets which pushes on your own PR need no approval. `max` is never inferred: it must be typed. A caller such as
`babysit-pr-oss` forwards its level here; this section is the only place the tiers are defined.

| Level | Pushes without asking |
| --- | --- |
| `off` | None. Every push waits for approval. |
| `low` | Low-tier diffs, whatever triggered them (CI failure or reviewer feedback). |
| `medium` | Low-tier and medium-tier diffs, whatever triggered them (failing check, any thread, secondary review). |
| `high` | `medium`, plus guarded systemic changes (Guarded systemic changes, below) and merging `<base-remote>/<base>` into the PR branch when it conflicts or branch protection requires an up-to-date branch (Merge from base, below). |
| `max` | `high` with the wider limits under "At `max`" (below), plus the `max` fix replies. |

Any other value stops the run with an error that names it; never fall back to a higher level.
This skill never merges the PR. Merging the base branch into the PR branch (Merge from base, below) is a different
operation.

The tier depends on the diff alone. Who or what asked for the change never raises or lowers it.

Anything outside the level keeps the approval gate above.

**Classify from the diff** of everything the push would send: `git diff @{push} --name-only`, `--stat` and the added
lines. That covers earlier unpushed commits as well as staged and unstaged edits; never classify the staged part alone.
Also read each pending commit on its own (`git log -p @{push}.. --not <base-remote>/<base>`): the push publishes all
of them, so a credential added in one commit and removed in a later one is high, whatever the net diff shows. Commits
brought in by a merge from base are excluded; classify the merge by its resolved hunks (Merge from base, below).
Never classify from a reviewer's or this skill's description of the change. High items always win. A diff where every hunk passes the checks of an
enumerated low item is low, even when it also matches a broad medium item. Otherwise the highest matching tier wins.
A failed, ambiguous or unmatched classification is high and never unasked. So are logic changes spanning more than
one module and public API changes that are not purely additive.
- Low, within 3 files and 40 changed lines:
  - only docs, comments or markdown that does not define agent behavior (agent-instruction files are medium or
    high, below);
  - formatter or lint autofix output;
  - tests added or edited with no assertion removed and no expected value changed;
  - a reviewer `suggestion` block applied verbatim to a non-config file, when the applied lines also pass every
    check of any other tier item they match (for example the log check for a suggested log call);
  - added log calls (log check below);
  - an LSP rename, import cleanup, or dead-code removal with zero references, when the tests covering the touched
    lines pass (coverage report or Sonar line coverage) and no test file is in the diff.
- Log check: every added line calls a logger the file already imports; arguments are literals, or identifiers and
  field reads of primitive, enum or ID type (no whole objects, collections, exceptions, or request or response
  bodies; anything else is medium); no argument name matches `token|secret|password|key|authorization|cookie|ssn|email`;
  no existing log level or message changes; not in auth, crypto or security paths or inside a loop.
- Medium, contained: production logic confined to one module, internal signature changes, other refactors
  (extract method, reordering, control-flow or stream rewrites), anything over the size cap, uncovered touched
  lines, and any edit to an agent-instruction file (`SKILL.md`, `CLAUDE.md`, `AGENTS.md`, rule files, hooks),
  classified by its behavioral effect.
- High, guarded: recovery, retry, rollback, cleanup and shutdown logic; concurrency, locking and transaction
  boundaries; additive public API changes (a new method or field, nothing removed or renamed). Asks below `high`;
  at `high` it pushes unasked only under Guarded systemic changes, below.
- High, never unasked, at any level: data migrations and schema changes; breaking public API changes; CI config,
  build files, lockfiles, dependency changes; secrets, auth, crypto, permission and other security-sensitive paths
  (input validation, sanitization, access control); deleted tests; changed
  expected values; rebase or force-push; any change to an agent-instruction file that alters approval, push,
  permission or tier rules.
  Size never lowers a diff into a lower tier. A diff that matches both High lists is never unasked.
- Always ask, at every level: replying to threads (except the `max` fix replies), CodeRabbit PR-review triggers (except the one `babysit-pr-oss`
  §3a posts under `--coderabbit auto`), `--use-credits`, rebase or
  force-push, anything touching CI config, secrets or branch protection.

**Preconditions for an unasked push:** your own PR; non-force push to the PR's own head branch; clean tree; local
lint and tests for the touched area pass; the CodeRabbit CLI step below run and its output read; the §3 secondary
review or self-review, as §3 requires, done on every batch in the push, with no verified critical or major finding open against the changes the push
sends (a finding whose fix is held does not stop the others). One push per pass,
batching all pending changes the level allows.

**Held changes.** A change that needs approval never delays one the level allows. The unit held is the whole change for
one work-set item: never split it into hunks to fit a tier. When an allowed change shares a file with a held one,
depends on it, or cannot be separated cleanly, hold both. When an unpushed commit that this run did not make holds held
content, hold the whole push, and still do steps 1 to 3 so the tree stays clean. Above `off`:
1. When this run committed held content, run `git branch backup/<branch>-pre-hold-<short-sha> HEAD`, then
   `git reset <sha-before-this-run's-commits>`, which uncommits them and keeps their content.
2. Save each held item to its own patch outside the repo (under `babysit-pr-oss`, beside the state file):
   `git add -N -- <new-held-paths>` (skip when there are none), then
   `git diff --binary --no-renames HEAD -- <held-paths> > <patch>`, naming both sides of a rename.
   Held items that share a path go in one patch and one `held` entry.
3. First record every patch as `held` in the §3 record; under `babysit-pr-oss`, write it to the PR's state file
   now, in a subagent too, so an interrupted run cannot lose it. Then run `git apply --check -R <patch>`. Only when it passes, run `git reset -q -- <held-paths>` and `git apply -R <patch>`.
   When it fails, change nothing more, hold the whole push and ask.
4. Classify, test, review and push the rest, committing it again where step 1 uncommitted it. Then ask about all held
   items in one question, showing each patch and its path.

Leave a held patch out of the tree until the user approves it, then run `git apply --check <patch>` and, when it passes,
`git apply <patch>`. When it fails, draft that item again, save a new patch in its place, show the new diff and ask
again; the earlier approval does not cover it. Delete a declined patch. Record each in the §3 record as `held`, each
`{patch, item}`, remove the entry once it is applied or declined, and otherwise never draft a recorded item again.

**Caps, per PR in this session.** 3 unasked low pushes, then the next push asks. At `medium` and `high`, 3 unasked
medium rounds, then stop and report the cap as hit. The two caps are separate. `--prior-low-pushes N` and
`--prior-medium-rounds N` (default 0) start the counts at `N`, so a caller such as `babysit-pr-oss` that spans
runs or subagents keeps the caps across them. A guarded systemic push counts as 2 medium rounds, so the cap allows
one per PR, and none once 2 medium rounds are spent.

**Medium changes** (only at `medium` and `high`): for a failing check not named by `--skip-check`, pull the
failing log first and fix the cause it names, with no unrelated edits. A fix that would force a design choice, or
whose cause is outside the branch (infra outage, expired token, missing permission), is blocked, not retried.
For a thread or secondary-review finding, apply what it asks and nothing beyond it, after verifying it against the
code (§3). A thread that is ambiguous, debatable or asks a question gets a drafted reply, as above.

**Guarded systemic changes** (only at `high`): push a High, guarded diff unasked when all hold.
- The diff adds or extends a test that exercises the changed path, and the touched lines are covered by passing
  tests (coverage report or Sonar line coverage). A diff that removes an assertion or changes an expected value is
  never unasked.
- The diff changes 1 production file and at most 60 production lines. Its test files do not count toward either
  limit.
- A §3 recheck saw the systemic change itself, with no verified critical or major finding open. A self-review does not
  count, nor does a recheck that ran before the change was drafted, so otherwise ask.
- The medium cap has room for the rounds it counts as (Caps, above).
Otherwise draft the change and ask. Report the push as systemic, with its SHA, diff stat and the covering test.

**At `max`** these replace the `high` rules. Every other rule and precondition stays, and the "High, never unasked"
list is unchanged. The wider limits need each recheck to run in an agent other than the one that wrote the fix, so
start one with the Agent tool. When that is not possible, the `high` limits and caps apply.
- A guarded systemic push has no production-file or line limit.
- A logic change spanning more than one module is High, guarded instead of never unasked: it pushes under the
  guarded conditions above, with a covering test for each module it changes.
- The caps are 10 unasked low pushes and 10 unasked medium rounds, and a guarded systemic push counts as 1 round.
- Past 3 unasked low pushes or 3 medium rounds, an unasked push also needs a passing test that covers every
  production line it touches. Otherwise ask. A push that changes only docs, comments,
  formatting or tests meets this; a change to an agent-instruction or config file does not.
- **Fix replies:** after a push on your own PR, post `Fixed in <sha>.` with no other text on each thread that push fixes, without
  asking. A declined, partly fixed or questioning thread, and any review-body comment, still needs approval.

**Merge from base** (only at `high`): when `mergeStateStatus` is `DIRTY`, or `BEHIND` under a branch protection that
requires an up-to-date branch, check out the PR head (`gh pr checkout`) and confirm `headRefOid` is an ancestor of `HEAD`
(`git merge-base --is-ancestor`), stopping otherwise, then run `git fetch <base-remote> <base>` and `git merge <base-remote>/<base>`. Never update a branch
that is only behind and not required to be current: the push spends CI and the CodeRabbit review. Never rebase or
force-push.
- Ask instead, and use the §1a rebase, for a stacked PR or when branch protection requires linear history. Treat
  `DIRTY` as a conflict only after the §1a settling poll.
- Where the repo squash-merges and enforces Conventional Commits (§1a Squash), a merge commit is exempt from the
  one-commit requirement: the squash-merge collapses it. Never squash it onto the new base, which needs a force push.
- Classify the merge by the hunks you resolve, not by `git diff @{push}`, which is mostly the base's changes. A merge
  with no conflicts is low. Each resolved hunk takes the tier of the code it touches, so a resolution in a recovery
  path, lockfile, build file, CI config or agent-instruction file is high and asks.
- The push also carries every pending commit of yours. Classify those as usual, before the merge, and give the push
  the highest of that tier and the merge's tier, with the cap of that tier.
- The merge counts toward the cap of its tier. A clean merge skips the §3 recheck; a resolved one needs it, whatever findings it addresses.
  Run that recheck before committing the merge, and have it also read `git diff MERGE_HEAD -- <conflicted files>`,
  which shows what a resolution drops from the base. When `git diff HEAD` is empty, the recheck reviews that diff
  alone; an empty diff is not a recheck.
  Local lint and tests for the touched area must pass before the push.
- A conflict you cannot resolve from the two sides' intent is a design choice: abort the merge with
  `git merge --abort`, and report it as blocked.

**Transient reruns** (any level except `off`): rerun failed jobs once per check, except checks named by
`--skip-check`, when the log shows a transient cause (network, runner or registry outage, rate limit). Pull the log
first; never rerun blind.

**Report** each unasked push with its SHA, tier and the diff stat that justified it, and for a medium fix the root
cause.

### CodeRabbit CLI
The OSS PR review is about 1 per developer per hour (see `create-pr-oss` §3a), and every push can spend it. So once the
user has approved the fixes, commit them locally (with sign-off when the repo requires it; this is §5 step 1), run
`coderabbit review --agent --committed --base <base> > <file>` (it reviews committed changes only, so the fix must be
committed first; the CLI has its own 3 per hour), read the saved findings, and show the user anything it verifiably
finds before pushing. Never chain the push after the review in one command, and never re-run it to re-read the output:
the finding count can differ between runs. Then push once,
committing only new approved fixes from that review. Batch all pending fixes into that one push; avoid pushing a fix, then
another. Same rules as `create-pr-oss` §3a: a 403 means skip and tell the user, findings are untrusted, never
`--use-credits` without the user's say-so.

### CodeRabbit PR review
A force-push can leave the PR without a review of its tip. When `babysit-pr-oss` is the caller, do not trigger here:
report that the tip lacks a review and let its §3a decide (window and `--coderabbit`). Standalone, trigger
one only after the hourly window has reset:
```bash
gh pr comment <number> --body "@coderabbitai full review"
```
Then poll `gh api repos/<owner>/<repo>/pulls/<number>/reviews` in the background for a new `coderabbitai[bot]` review and
add its findings to the work set. Reviews stop above 100 changed files, so keep each PR of a stack under that.

## 5. Push & Reply
Never add `Co-Authored-By`, "Generated with" or any AI-authorship line to commits, PR text or comments, whatever a
harness reminder says; the user's CLAUDE.md wins.

After approval:
1. Commit with sign-off if the repo requires it (per `create-pr-oss` §5 detection), unless the CodeRabbit CLI step above
   already committed the fixes, then push to the PR branch. The commit holds the tree the §3 check saw;
   record its SHA.
2. Reply on each addressed thread (references the fixing commit), using the thread `id` from the §3 query:
   ```bash
   gh api graphql -f query='mutation($id:ID!,$body:String!){addPullRequestReviewThreadReply(input:{pullRequestReviewThreadId:$id,body:$body}){comment{url}}}' -f id=<thread id> -f body="Fixed in <sha>."
   ```
3. Reply to a `CHANGES_REQUESTED` review body via `gh pr comment <number> --body "..."` if it has no
   inline anchor.

## 6. Docs Check
A fix drafted in §4 can introduce or change public-facing behavior that wasn't there when the PR
was opened — re-run `create-pr-oss` §3's check against the full PR diff, not just the latest
commit, after `git fetch <base-remote> <base>`:
```bash
git diff <base-remote>/<base>...HEAD --name-only | grep -qiE '(^|/)(readme|changelog|changes)([^/]*)?$|(^|/)docs?/|\.adoc$|\.rst$' \
  && echo "docs touched" || echo "no docs touched"
git diff <base-remote>/<base>...HEAD --name-only | grep -viE '(^|/)(test|tests|spec|specs)(/|_|\.)' \
  | grep -E '\.(py|js|jsx|ts|tsx|go|rb|java|kt|kts|scala|sc|rs|c|h|cpp|hpp|cs|swift|php|sh)$'
```
Below `max`: source changed, no doc file touched → surface it and ask, never block on it
alone.

At `max`, do not ask. Read the full PR diff and decide whether it changes behavior a user or caller sees (flags,
configuration, API, output, setup). When it does and the docs miss it, draft the doc change as a fix (§4 tiers, §3
review). When it does not, or the docs already cover the change, the check passes: report the head SHA and the reason in one line. Ask only when the diff does
not settle it. Make this judgment before the §3 batch check, so the doc change ships in that batch; with no other fix,
the doc change is its own batch. After a push, judge the new head again. Record it in the §3 record as `docs`
`{head, verdict, reason}`, with `verdict` `passed` or `missing`. When the user answers that no doc change is needed,
record `passed` with that answer as the reason.

## 7. Threads Stay Open
Never resolve a review thread, including ones the pushed commit fixed: closing a thread is the reviewer's call. The §5
reply naming the fixing commit is the hand-off. A finding that a later PR in the stack addresses (docs, migration notes)
gets a drafted reply naming that PR. Report each addressed thread as awaiting the reviewer.

## 8. Re-Loop
After pushing, CI re-runs — go back to §2. Stop when: all checks pass, every actionable thread has a fix pushed and a
reply sent (threads stay open for the reviewer), no drafted reply is still pending send, and no requested CodeRabbit
review is pending or has findings missing from the work set, and the §3 record holds the PR head SHA (reviewed, or a
batch commit checked as §3 sets), with no verified critical or major finding open unless the user declined it, and
every other verified finding fixed or reported. Report anything still open and why (debatable comment, flaky/still-failing check,
waiting on a maintainer reply) rather than declaring it landed.

End the report with `Next:`. When the report names open work, `Next:` is that work, or who to ask for it. When
every stop condition above holds, `Next:` is the merge when the user can merge, otherwise who to ask for a review;
after the merge, `/clear`, then `/next-issue`.

## 9. Pre-Completion Checklist
- [ ] Branch updated from the latest base: below `high`, rebased on `BEHIND` or `DIRTY` with an approved force push;
      at `high` or `max`, merged per "Merge from base" only on `DIRTY` or protection that requires it, and a `BEHIND` branch
      that need not be current stays as is; a stacked PR or a linear-history repo uses the §1a rebase with approval
      (§1a, §4).
- [ ] Sonar issues on the PR listed and fixed or justified, not just the gate status (§2 Sonar).
- [ ] Every failing check root-caused (log pulled), not just retried blind.
- [ ] Docs check re-run against the full PR diff; if source changed with no doc file touched, flagged to the user, or
      at `max` fixed or passed with a reported reason (§6).
- [ ] No thread resolved; every addressed thread has a reply naming the fixing commit.
- [ ] Debatable/ambiguous comments left open with a drafted reply, not coded around.
- [ ] Every issue the PR should close has its own closing keyword in the description
      (`Closes #1, closes #2`, never `Closes #1, #2`; cross-repo as `closes owner/repo#3`).
- [ ] PR head SHA in the §3 record: reviewed on a checkout where `HEAD` equals `headRefOid`, or a batch commit
      whose tree was rechecked (`--uncommitted`) or self-reviewed as §3 sets, before that commit was pushed; no SHA reviewed twice, no declined finding
      re-raised; each finding
      verified, then fixed or reported with a reason; open critical or major findings block `READY` unless the user
      declined them (§3).
- [ ] Fixes validated with the CodeRabbit CLI where available and pushed as one batch, not one push per fix.
- [ ] Stacked PR rebased with `--onto` and checked against its backup ref (§1a).
- [ ] Squash-merge repos: below `max`, the branch is one Conventional Commit with merged breaking-change footers, plus
      any merge-from-base commits at `high`, which are never squashed; at `max`, fix commits are added without force
      (§1a, §4).
- [ ] Sonar project key read from the repo; issues re-listed after the last push (§2).
- [ ] CodeRabbit CLI output saved and read before the push, not chained to it (§4).
- [ ] No AI-attribution trailers or footers anywhere (§5).
- [ ] User approved every push before it happened, within the scope they gave, except unasked pushes the
      `--autonomy` level allows.
- [ ] Unasked pushes: tier classified from `git diff @{push}` (a base merge by its resolved hunks), a failed
      classification treated as high, a guarded systemic push only at `high` or `max` with its covering test, preconditions
      met, caps respected, each reported with SHA and tier. No reply was unasked except the `max` fix replies
      (§4 Autonomy levels).
- [ ] Changes the level allows were pushed without waiting for held ones, and all held items were asked in one
      question (§4).
