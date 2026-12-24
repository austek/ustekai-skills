---
name: shell-coding-standards
description: Use when writing, reviewing or refactoring shell scripts - `.sh`, `.bash` or `.zsh` files, files with a shell shebang, git hooks, or multi-line `run:` blocks in CI workflows.
paths:
  - "**/*.sh"
  - "**/*.bash"
  - "**/*.zsh"
---

# Shell Standards

The repository's own conventions beat these rules.

## Shape

- Start a Bash script with `#!/usr/bin/env bash` and `set -euo pipefail`. A script that must run under `sh` uses only
  POSIX syntax. Keep the interpreter of an existing zsh script.
- Keep the top level to argument checks and a few function calls.
- Move to Python when the script needs nested data, JSON editing beyond `jq`, or arithmetic on non-integers.

## Where `set -e` does not stop the script

- A command in `if`, `while`, `&&`, `||` or `!`, and every function called from there.
- A command substitution inside `local x=$(cmd)`. Declare first, then assign.
- A failing command in `<(...)`.

Check the status explicitly in these places.

## Data

- Quote every expansion. Keep argument lists in arrays: `cmd "${args[@]}"`.
- Read file names with `find -print0` and `while IFS= read -r -d ''`. Do not parse `ls`.
- Put `--` before a path argument that can start with `-`.
- Before `rm -rf "$dir/..."`, require the variable: `"${dir:?}"`.

## Effects

- Create temporary files with `mktemp` and remove them in an `EXIT` trap.
- Write a file beside its target, then `mv` it into place.
- A second run must be safe.
- Never pipe a download into a shell. Verify a checksum or signature before you run it.
- Keep secrets out of arguments and `set -x` output.

## Validate before you report

```bash
bash -n script.sh && shellcheck script.sh && shfmt -d script.sh
zsh -n script.zsh   # ShellCheck does not support zsh
```

Fix a ShellCheck finding. Disable one only with a written reason that the user approved. Test the failure path as well as
the success path, with the external commands stubbed on `PATH`. When a tool is not installed, say which check did not
run.
