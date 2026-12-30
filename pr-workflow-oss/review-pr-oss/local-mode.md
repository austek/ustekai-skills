# Local Mode (`--branch` / `--uncommitted` / `--self`)

Part of [review-pr-oss](SKILL.md). Section numbers (`§N`) refer to that file. Local Mode reviews your own work in the
current checkout. `--self` means `--branch --uncommitted`. A PR number, URL or `--team`/`--my-teams` alongside a local
flag is a conflict: ask which one is meant.

| Flags | Diff |
|---|---|
| `--branch` | `<remote>/<base>...HEAD` |
| `--uncommitted` | `HEAD` against the working tree, plus untracked files |
| both | the merge base of `<remote>/<base>` and `HEAD` against the working tree, plus untracked files |

1. Skip this step for `--uncommitted` alone. Otherwise `<base>` is the repo's default branch
   (`gh repo view --json defaultBranchRef`), or the branch the user names for a stacked branch; never the branch's own
   upstream, which hides pushed commits. `<remote>` is the remote that points at the repository the PR targets (`upstream`
   when it targets the parent of your fork, `origin` when it targets your own fork or repo, as for a stacked parent
   branch), so a stale fork cannot add unrelated changes. Run `git fetch <remote> <base>` and diff
   against `<remote>/<base>` with the same fetch-and-diff mechanics as §1 step 7.
2. Run in the current checkout: no PR fetch. With `--uncommitted`, list untracked files from the repository root
   (`git rev-parse --show-toplevel`) with `git ls-files --others --exclude-standard`. Read each in full unless it is
   over 1 MB: list those as unreviewed in step 5. `git diff` omits untracked files; `--branch` alone ignores them.
   When the invocation text explicitly limits the review to named files, limit the diff and the untracked list to them.
   A file that is only mentioned, for example as a focus, does not limit the review.
   When the invocation text names an extra diff command, as a merge recheck does with `git diff MERGE_HEAD -- <files>`,
   review that diff too. When the diff and any extra diff are both empty, there is nothing to review: say so and stop.
3. With `--branch` alone and uncommitted edits present (`git status --porcelain`), read `<sha>` with
   `git rev-parse HEAD` in the current checkout, which may itself be a worktree. Run the rest of this step in a temporary
   `git -C <repo> worktree add --detach <repo>/.claude/worktrees/review-branch <sha>`, excluded from git as in §1 step 3,
   and remove it afterward, so edits made since the last commit stay out of delegation and `current_code`. Run §3 (repo rules and
   skills, language personas) against the changed files, reading them from the base where one exists, then §4 delegation
   against the local diff as a first round, ignoring `<huntRange>`, `<head>` and team scope. Without the
   Agent tool (inside a subagent), run the §4 hunt inline instead: read the diff and changed files against the §3
   guidance, verify each finding as §4 requires, and name the inline run in step 5. Take
   `current_code` from the files in the directory under review. Skip: review-mode detection, §2, the Gates, API-compatibility,
   sign-off/CLA and linked-issue bullets of §3, the requirement mapping in §4, §5, §6 except the Findings Format, and §7.
4. Print the findings in chat, grouped by severity in the §6 Findings Format, each as `path:line — **label**: text`
   (`**label**: text` alone for a cross-cutting finding with no line). Post nothing and call no GitHub write API.
   With `--html`, also call the `dev-utilities:to-html` skill: title `Review: <repo> <branch>`, one card per finding
   grouped by severity, each with its `path:line`, label, text and `current_code`, all HTML-escaped, written to
   `${TO_HTML_DIR:-$HOME/notes/html}/<YYYY-MM-DD>-review-<repo>-<branch>.html`. In the file name, replace every
   character of the branch outside `A-Za-z0-9._-` with `-`.
   Add no finding that the chat list lacks. When the skill is not installed, say so and keep the chat output only.
5. Report counts by severity, which diff was reviewed (flags, base, number of untracked files, the file limit when one applies), the findings cut by
   `--no-nits` and `--max-findings`, and any file left unreviewed. Without `--self`, end with `Next:` — judge each
   finding yourself, then `/create-pr-oss`, or `/land-pr-oss <pr>` when the branch already has a PR.
6. With `--self` only: ask which findings to fix (AskUserQuestion, default none). Re-read each chosen finding's code
   in the checkout, apply the fix with `Edit`, and run the targeted tests for the touched files. Fix one round, then
   stop: a second review needs a new request. Never commit, push or call a GitHub write API; leave the fixes in the
   working tree. Report each fix, each finding left unfixed with its reason, and the test result. When the diff
   exceeds 200 changed lines or touches CI, auth, rollback or sudo code, say that an independent recheck is still
   due. End with `Next:` — commit the fixes, then `/create-pr-oss`, or `/land-pr-oss <pr>` when the branch already has a PR.
