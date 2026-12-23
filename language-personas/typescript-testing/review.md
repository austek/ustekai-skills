# TypeScript test review checklist

For reviewing changed tests. Repo rules win. Summary: [SKILL.md](SKILL.md).

| When a test | Verify | Severity |
|---|---|---|
| Covers a fix or new behavior | It fails without the production change | Important |
| Asserts feedback such as a "Copied" message | It also asserts the effect, such as what was copied | Important |
| Covers a guard | It asserts what must not happen | Important |
| Calls an async API, matcher or user event | It is awaited | Critical |
| Dispatches a synthetic event where `preventDefault` matters | The event is `cancelable` | Important |
| Waits for UI | It retries on the expected state, with no fixed delay | Important |
| Depends on animation, debounce or double-click timing | It controls time or cannot race it | Important |
| Queries by test id or CSS | A role and name query would not miss an accessibility defect | Suggestion |
| Covers a union or variant prop | Every variant with distinct behavior is covered | Suggestion |
| Mocks a module | The mock applies in this runner and matches the real shape | Important |
