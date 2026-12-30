# Agent rules

## Layout

Each plugin is a top-level directory. `.claude-plugin/marketplace.json` is the registry. Do not commit `.superpowers/`.

## Plugin versions

Every plugin directory has a `version` in `.claude-plugin/marketplace.json`. Bump it in the same PR as any change under that directory.

- Minor: new behavior, new flags or skills, changed defaults.
- Patch: bug fixes, docs, tests, internal refactors.
- Plugins: `jvm-standards`, `java-standards`, `kotlin-standards`, `scala-standards`, `python-standards`, `rust-standards`, `typescript-standards`, `gitops-standards`, `shell-standards`, `learning`, `pr-workflow-oss`, `architecture`, `productivity`, `dev-utilities`.
- The language plugins and `learning` share the `language-personas/` directory and list their own skills and commands. A change to a skill bumps the plugin that lists it, and every plugin whose skills link to the changed file, because each installed plugin has its own copy.
- `java-standards`, `kotlin-standards` and `scala-standards` depend on `jvm-standards`. A settings file that enables one of them must enable `jvm-standards` too.
- `pr-workflow-oss` also declares the version in `pr-workflow-oss/.claude-plugin/plugin.json`; keep both equal.
- Bump once per PR, from the version on `origin/main`. A follow-up commit on the same PR does not bump again.
- A PR touching several plugins bumps each of them.
- CodeRabbit flags a PR that changes a plugin without a bump.

## Commits and branches

- Commit subject: `<type>[(<scope>)]: <subject> (NO_ISSUE)`, or `(#<issue>)` when an issue exists. Recent history uses `<plugin>: <subject> (NO_ISSUE)`.
- Branch: `<type>/<ID>_<snake_case_description>`, for example `feature/NO_ISSUE_claude_remote_account_with`.
- No `Co-Authored-By` trailers, "Generated with" footers or any AI-authorship line in commits, PR text or comments.

## Skills

- Every `SKILL.md` has frontmatter `name` and a `description` that states when the skill triggers.
- Section references (`§N`) match the headings they cite; argument tables and checklists match the body.
- A step that pushes, posts, merges or deletes needs an approval gate or an explicit, bounded exception.
- When a plugin gains or changes a skill, update its entry in `README.md`.

## Tests and lint

- `claude-remote`: `python3 -m pytest dev-utilities/claude-remote/tests -q`.
- `context-spend`: `python3 -m pytest dev-utilities/context-spend/tests -q`.
- `audit`: `python3 -m pytest dev-utilities/audit/tests -q`; new behavior needs a test there.
- `nuke-comments`: `python3 -m pytest dev-utilities/nuke-comments/tests -q`.
- `explain-diff-html`: `python3 -m pytest dev-utilities/explain-diff-html/tests -q`.
- `to-html`: `python3 -m pytest dev-utilities/to-html/tests -q`.
- `pr-workflow-oss`: `python3 -m pytest pr-workflow-oss/tests -q` covers `scripts/babysit_sweep.py` and its `hooks/hooks.json` entry.
- `pr-workflow-oss` pane: `claude plugin test pr-workflow-oss` runs the TypeScript hook tests in `pr-workflow-oss/hooks/`.
- `scripts/check_catalog.py`: `python3 -m pytest scripts/tests -q`.
- Catalog: `python3 scripts/check_catalog.py` (CI runs it) fails when `docs/catalog.md` misses a plugin, skill or command in the marketplace, or names one that no longer exists.
- Shell scripts pass `shellcheck`; Python passes `ruff check .` under the repo `ruff.toml`.

## claude-remote

- A flag change goes in `scripts/claude-remote`, the `SKILL.md` argument-hint, usage line and body, and the tests.
- Line 2 of the script is the usage comment; `--help` prints it.
- `--install-boot` runs a copy at `~/.local/share/claude-remote/claude-remote`, so installed units need `--install-boot` rerun to pick up script changes.

## Comments

- No comments by default; a comment states a consequence the code cannot show.
- Run `pr-review-toolkit:comment-analyzer` on the diff before opening or updating a PR that adds or changes comments.
