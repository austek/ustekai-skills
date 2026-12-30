# ustekai-skills

Personal Claude Code skills and commands, packaged as a plugin marketplace.

## Install

In Claude Code:

```
/plugin marketplace add austek/ustekai-skills
```

Not sure what you need? See the [catalog](docs/catalog.md): a flowchart that
maps what you are doing to the right skill, plus pros and cons per plugin.

Then enable whichever plugins you want:

- `jvm-standards` — rules shared by Java, Kotlin and Scala (`jvm-*`),
  `spring-standards` and `/jvm`.
- `java-standards`, `kotlin-standards`, `scala-standards` — coding-standards,
  testing and tooling personas with review checklists; `kotlin-standards` also
  has `ktor-standards` and `/kotlin`, `scala-standards` has `/scala`. Each depends
  on `jvm-standards`: when you enable one in a settings file, enable
  `jvm-standards` there too.
- `python-standards`, `rust-standards` — coding-standards, testing and tooling
  personas, with `/python` in `python-standards`, and `/rust` and `/c` in
  `rust-standards`.
- `typescript-standards` — TypeScript and React coding-standards and testing personas.
- `gitops-standards` — Kubernetes, Kustomize, Helm and Argo CD standards with a review checklist.
- `shell-standards` — shell script standards with a review checklist.
- `learning` — a JVM systems mentor and a polyglot tutor.
- **Upgrading:** `language-personas` and `language-personas-extra` no longer
  exist. In your settings files, replace their entries with the plugins above
  that you need, then run `claude plugin install <name>@ustekai-skills` for
  each. Add `--scope project` for a plugin enabled in `.claude/settings.json`,
  or `--scope local` for one in `.claude/settings.local.json`. The same steps apply to `jvm`, `java`, `kotlin`,
  `scala`, `python`, `rust` and `typescript`: each now ends in `-standards`.
- `pr-workflow-oss` — four skills take an epic across several repos of one owner:
  `epic-plan` audits the repos and writes one reviewed plan file, `epic-file` turns
  an approved plan into an epic issue with sub-issues and "blocked by" links in each
  repo, `epic-run` takes one wave of unblocked issues to reviewed commits with one
  agent and one worktree per issue, and `epic-status` reports progress, blockers and
  merge order. State lives in GitHub, each repo's own instruction files hold the
  project rules, and nothing is filed, pushed or merged without your approval.
  `next-issue` takes the next workable issue to a pushed
  commit, following the repo's own delivery rules. It keeps triage state in GitHub
  labels where you can triage, and in `.claude/issue-triage.md` elsewhere. Where
  you cannot push, it works from your fork with one PR per issue, and asks before
  it creates the fork or opens the PR, and before it comments where you cannot triage. Each run ends with the next
  step. It also covers open/review/land for a PR on a personal or open-source repo
  (`review-pr-oss` reviews the whole diff once, limits later rounds to the
  fixes, and loads the review checklists available from the language,
  `shell-standards` and `gitops-standards` plugins; `/review-pr-oss --self` reviews your branch and working tree, then
  fixes the findings you pick without committing or pushing, and `/create-pr-oss` runs it before the first push),
  and babysit your open PRs across a repo, user, or org (`/babysit-pr-oss`,
  which leaves checks that also fail on the base branch or at the same step on
  two other open PRs alone
  and reports them as environmental). `--autonomy off|low|medium|high|max` sets
  which pushes need no approval, by the diff's impact and never by who asked:
  `low` takes low-impact diffs, `medium` adds contained behavior changes, `high`
  adds one small, test-covered systemic fix (recovery, retry, concurrency,
  additive API) and merging the base branch when it conflicts or must be
  current, and `max` widens those limits, posts "Fixed in" replies and adds a
  squash-merge at `READY` (with `--admin`, also past a missing required review).
  At `max` it also settles the docs check itself, lets a fixed bot thread stop
  blocking after a second agent confirms it, adds fix commits instead of
  force-pushing one, and merges where the repo deletes the merged branch.
  Migrations, breaking API, CI, dependencies, secrets
  and auth always ask. `/babysit-pr-oss <repo>#<N> --wake` runs a PR's scheduled wake-up
  now, with its flags and counters. `epic-status --html` and a local `/review-pr-oss --html` also write an HTML page
  through `dev-utilities`' `to-html`, when installed. `/land-pr-oss` also runs `/review-pr-oss --branch` on the PR head
  and `--uncommitted` on a fix batch that changes code for a critical or major finding or a failing check, or resolves
  a merge conflict, and works its verified findings; an
  open critical or major one blocks `READY`. A session-start hook marks the
  state file of a merged or closed PR `CLOSED`, so the pane drops it, and
  deletes `CLOSED` files after `BABYSIT_PURGE_HOURS` hours (default 24).

  The plugin also draws a pane and adds commands (`/babysit-pane` prints the
  state, `/babysit-panel` shows or hides the pane) for the PRs `/babysit-pr-oss`
  watches. The `panel` option sets when the pane opens: `auto` (default) opens
  it when a session starts and a PR is watched, `command` opens it only from
  the band's button or `/babysit-panel`, and `off` draws no pane or band and
  runs no poll, leaving `/babysit-pane`. The pane shows two rows per PR, pages to fit its height, cycles
  through repos with one button and keeps closed and merged PRs on a "closed"
  tab. Each open PR on screen has a "run now" button. On a `WAITING` PR whose
  watch saved its prompt, it submits `/babysit-pr-oss <repo>#<N> --wake`, which
  runs the scheduled wake-up early; the button reads "run now (may merge)"
  ("run (may merge)" in a narrow pane) when that watch may merge, and a watch from another session shows "watched in
  another session" instead of a button. When the owning session's `--wake`
  refuses its watch, the row shows "watch broken" with the reason, and the
  button starts a fresh run at `--autonomy off`. Otherwise it submits
  `/babysit-pr-oss <repo>#<N> --cycles <left>` (the cycles a live watch had left, or 1
  without one) with the `--autonomy`, `--coderabbit`,
  `--maintainer` and watch flags of the PR's last run; a flag the state file lacks becomes
  `off`, `ask` or `--no-watch`. The pane shows only in the terminal; web and
  mobile get the printed text. The pane was a separate `babysit-pane` plugin
  before `pr-workflow-oss` 1.25.0: if you installed it, run
  `/plugin uninstall babysit-pane`.
- `architecture` — deep-module design, domain modeling, architecture
  improvement, spikes, design docs, and scaffolding a repo from a reference.
  `improve-codebase-architecture` uses `productivity`'s `grilling`, and `dev-utilities`' `to-html` for its report, when
  installed.
- `productivity` — plan-sharpening interviews, agent handoffs, questionnaire
  generation, `wait-what` to re-pitch an unclear reply in simpler words, and
  the `/decide` command to walk through open questions in tabbed rounds of up
  to 4 and run the action each picked option names.
  `grill-with-docs` needs the `architecture` plugin for its glossary and ADR
  writing.
- `dev-utilities` — misc skills: IDE MCP tool selection, comment
  cleanup, code-claim verification, business analysis, HTML diff explanations (folding sections, highlighted code),
  themed light/dark HTML pages (`to-html`), starting remote Claude sessions in tmux, moving settings changes into a
  profile file (`claude-settings-split`), CodeRabbit audits (`/coderabbit-audit`),
  budgeted sharded repo audits (`/audit`, `/full-audit`), and `context-spend` (context cost report plus a
  `UserPromptSubmit` warning once per `CTX_GUARD_THRESHOLD` crossing, plus an
  optional `statusline` command you wire into your own `statusLine` setting).

## Update

Refresh the marketplace, then update each installed plugin. Restart Claude Code
afterwards.

```
/plugin marketplace update ustekai-skills
```

or from a shell:

```
claude plugin marketplace update ustekai-skills
claude plugin update dev-utilities@ustekai-skills
```

Claude Code caches each plugin by the `version` in `.claude-plugin/marketplace.json`.
A skill or command change is not picked up until that plugin's version is
bumped, so bump it once in the same PR as the change, from the version on
`origin/main`.

Some skills in `architecture` and `productivity` are adapted from
[mattpocock/skills](https://github.com/mattpocock/skills) (MIT) — see
`THIRD-PARTY-LICENSES.md`.

`dev-utilities/explain-diff-html` is adapted from the original skill by Dan Hoizner.

Note: `analysis`, `pr`, and `story` commands (in `dev-utilities`) read voice
and style rules from your own project's `CLAUDE.md`. Without one, they fall
back to sensible defaults.
