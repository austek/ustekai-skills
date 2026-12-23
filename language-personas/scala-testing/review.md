# Scala test review checklist

For reviewing changed tests. Rules with examples: [SKILL.md](SKILL.md).

| When a test | Verify | Severity |
|---|---|---|
| Returns an `IO` or `Future` | The suite runs or awaits it, so its assertions count | Critical |
| Holds several assertions or effects | None is discarded before the last expression | Critical |
| Covers a fix or new behavior | It fails without the production change | Important |
| Waits for async work | It uses a test clock or a condition, not `Thread.sleep` | Important |
| Expects a failure | It checks the error type | Important |
| Uses a property test | The generator reaches the edge cases and discards few inputs | Suggestion |
| Shares a fixture | Tests pass alone and in any order | Important |
