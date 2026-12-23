# Java test review checklist

For reviewing changed tests. Rules with examples: [SKILL.md](SKILL.md).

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
