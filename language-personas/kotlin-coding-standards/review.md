# Kotlin review checklist

For reviewing a diff. Skip what the compiler or the repo's linters report. Rules with examples: [SKILL.md](SKILL.md).

| When the diff | Verify | Severity |
|---|---|---|
| Catches `Exception` or `Throwable`, or uses `runCatching` around suspend code | `CancellationException` is rethrown | Critical |
| Launches a coroutine | Its scope has an owner that cancels it, and a failure reaches someone | Critical |
| Takes a value from Java | Its nullability is declared, not left as a platform type | Important |
| Adds `!!` | It is in a test where null is itself the failure: see `null-safety-no-bang-bang` | Important |
| Adds `lateinit` or an unchecked cast | No reachable path fails at runtime | Important |
| Calls blocking code from a coroutine | It runs on a dispatcher meant for blocking work | Important |
| Calls `runBlocking` outside `main` or tests | It cannot block a request or UI thread, or deadlock | Important |
| Shares mutable state between coroutines | Access is confined or guarded across suspension points | Critical |
| Collects or exposes a `Flow` | Cold or hot matches the consumer, and collection stops with its lifecycle | Important |
| Changes a `data class` | `equals`, `copy` and serialized form still fit callers | Important |
| Adds a sealed subtype or enum constant | No `when` with `else` hides it | Important |
| Deserializes into Kotlin types | A missing or null field cannot produce a null in a non-null property | Important |
