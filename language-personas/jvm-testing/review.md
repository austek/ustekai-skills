# JVM test review checklist

For reviewing changed tests. Rules with examples: [SKILL.md](SKILL.md).

## Every test

| When a test | Verify | Severity |
|---|---|---|
| Covers a fix or new behavior | It fails without the production change | Important |
| Asserts an outcome | It checks the result, not only that a call happened or nothing threw | Important |
| Exercises a failure path | It asserts the exception type and what must not happen, such as no write | Important |
| Runs async code | It waits on a condition, not on `Thread.sleep` | Important |
| Asserts inside a callback, lambda or loop | The assertion is certain to run | Important |
| Uses static or shared state | It passes alone and in any order | Important |
| Mocks a collaborator | The stub matches what the real one does, including errors | Important |
| Covers a branch over an enum or sealed type | Every variant with distinct behavior is covered | Suggestion |
| Uses the current time, randomness or locale | The value is fixed | Suggestion |

## Tests that start real dependencies

| When a test | Verify | Severity |
|---|---|---|
| Starts a container | An explicit wait strategy proves readiness, not only an open port | Important |
| Shares a container across tests | Each test cleans up or isolates its data | Important |
| Binds a port or a name | It is dynamic, so parallel runs do not collide | Important |
| Pins an image | The tag is fixed and matches production's major version | Suggestion |
| Is skipped when Docker is missing | CI still runs it | Important |
