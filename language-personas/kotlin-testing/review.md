# Kotlin test review checklist

For reviewing changed tests, together with the [Java test checklist](../java-testing/review.md). Rules with examples: [SKILL.md](SKILL.md).

| When a test | Verify | Severity |
|---|---|---|
| Tests suspend code | It uses `runTest`, with no real delay or `runBlocking` | Important |
| Uses injected dispatchers | They are test dispatchers on the same scheduler | Important |
| Asserts a `Flow` | Every expected emission and completion or error is consumed | Important |
| Launches from the code under test | The test advances the scheduler before it asserts | Important |
| Uses a relaxed MockK | A default answer cannot make a broken path pass | Important |
| Verifies a suspend call | It uses `coVerify` | Suggestion |
