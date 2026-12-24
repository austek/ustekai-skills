# Shell review checklist

For reviewing changed scripts. Rules: [SKILL.md](SKILL.md).

| When a script | Verify | Severity |
|---|---|---|
| Deletes or moves with a variable path | An empty or unset value cannot widen the target | Critical |
| Builds a command from input | No `eval` and no unquoted expansion reaches a shell | Critical |
| Handles a secret | It appears in no argument list, log or trace | Critical |
| Downloads and runs something | A checksum or signature is checked first | Critical |
| Calls a function in a condition | A failure inside it still stops the work | Important |
| Changes state in several steps | A failure between steps leaves a usable state | Important |
| Is run twice | The second run does no harm | Important |
| Uses GNU-only options | Every target platform has them | Important |
| Has a `shellcheck disable` | It has a written reason that the user approved | Important |
| Leaves temporary files | An `EXIT` trap removes them | Suggestion |
