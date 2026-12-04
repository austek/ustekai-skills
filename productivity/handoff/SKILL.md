---
name: handoff
description: >-
  Compact the current conversation into a handoff document for a fresh agent to pick up. Use when the
  user types /handoff before clearing the session or moving the work to another agent.
argument-hint: "What will the next session be used for?"
disable-model-invocation: true
---

> Adapted from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT) — see `THIRD-PARTY-LICENSES.md`.

# Agent Handoff Document Generation

Summarize the current conversation so a fresh agent can continue the work.

## Requirements
- **Destination**: Save the document as `handoff-<YYYY-MM-DD>-<HHMM>.md` in `${CLAUDE_CONFIG_DIR:-~/.claude}/scratches/handoff/`. If a dev ticket, issue, or PR number is available for the work, save under a subfolder named for it (e.g. `.../handoff/DEV-1234/`); otherwise save directly in the `handoff/` directory. Do NOT save in the current workspace. Never overwrite an existing handoff: if the path exists, add `-2`, `-3`, and so on before `.md` until the name is free.
- **Path**: After writing, print the resolved absolute path of the document so the user can pass it to the next session.
- **Location**: Record the repo path, branch, and working directory (worktree, if any) the work lives in.
- **Focus**: Use `$ARGUMENTS` (if provided) as the description of the next session's focus and tailor the document accordingly.
- **Content**: Must include a "Suggested skills" section outlining which skills the next agent should invoke.
- **References**: Do NOT duplicate content already captured in other artifacts (specs, plans, ADRs, issues, commits, diffs). Reference them by path or URL instead.
- **Security**: Strictly redact any sensitive information (API keys, passwords, PII).
