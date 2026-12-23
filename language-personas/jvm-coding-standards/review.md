# JVM review checklist

For reviewing a diff in any JVM language. Skip what the compiler or the repo's linters report. Rules with examples: [SKILL.md](SKILL.md).

| When the diff | Verify | Severity |
|---|---|---|
| Logs a value or an exception | No secret, token or personal data reaches the log, also through `toString` | Critical |
| Deserializes untrusted data | No Java serialization and no open polymorphic typing | Critical |
| Changes a serialized class or an `ObjectMapper` | Old payloads still read, and unknown or missing fields behave on purpose | Important |
| Acquires a database connection or transaction | It comes from the pool, is released on failure, and does not span a remote call | Critical |
| Adds lazy initialization or a cache | Publication is safe under concurrency, and the cache has a bound and invalidation | Important |
| Runs blocking work on virtual threads or an event loop | No pinning and no blocked loop on the targeted JDK | Important |
| Adds a remote call | It has a timeout, and retries are bounded and safe to repeat | Important |
| Changes build dependencies | `api` or `implementation` matches what the public signatures expose | Suggestion |
