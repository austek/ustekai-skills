# Scala test review checklist

For reviewing changed tests, together with the [JVM test checklist](../jvm-testing/review.md). Rules with examples: [SKILL.md](SKILL.md).

| When a test | Verify | Severity |
|---|---|---|
| Returns an `IO` or `Future` | The suite runs or awaits it, so its assertions count | Critical |
| Holds several assertions or effects | None is discarded before the last expression | Critical |
| Depends on elapsed time | It uses a test clock | Important |
| Expects a failure as a value | It checks the error type, not only that it failed | Important |
| Uses a property test | The generator reaches the edge cases and discards few inputs | Suggestion |
