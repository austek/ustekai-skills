# Scala review checklist

For reviewing a diff. Skip what the compiler or the repo's linters report. Rules with examples: [SKILL.md](SKILL.md).

| When the diff | Verify | Severity |
|---|---|---|
| Builds an `IO` or `Future` | It is run or sequenced, not discarded | Critical |
| Acquires a resource | `Resource` or `Using` releases it on failure and cancellation | Critical |
| Shares a `var` or mutable collection across fibers or futures | Access is atomic | Critical |
| Blocks a thread inside an effect | It runs on the blocking pool | Important |
| Recovers from an error | It does not swallow failures the caller must see | Critical |
| Performs a multi-step mutation in a cancelable effect | Cancellation cannot leave half-done state | Important |
| Calls `Option.get` or `asInstanceOf` | It is not used: see `null-option-avoid-option-get` and `anti-patterns-no-asinstanceof-casts` | Important |
| Calls `.head` or a similar partial method | No reachable input fails | Important |
| Takes a value from Java | It is wrapped in `Option` at the boundary | Important |
| Adds `case _` over a sealed type | A new variant cannot be silently ignored | Important |
| Starts a `Future` before a for-comprehension, or inside it | Parallel or sequential order matches the intent | Important |
| Changes a case class or codec | Old payloads still read, and binary compatibility holds for libraries | Important |
| Adds a given or implicit conversion | It cannot change resolution at unrelated call sites | Suggestion |
