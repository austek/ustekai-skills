# Java review checklist

For reviewing a diff. Skip what the compiler or the repo's linters report. Rules with examples: [SKILL.md](SKILL.md).

| When the diff | Verify | Severity |
|---|---|---|
| Catches an exception | It is handled or rethrown with its cause; `InterruptedException` restores the interrupt flag | Critical |
| Opens a stream, connection, lock or executor | Every path closes it, including a failure during construction | Critical |
| Shares mutable state across threads | Compound actions are atomic, not only each call | Critical |
| Uses `ThreadLocal` on pooled threads | The value is removed after use | Important |
| Builds SQL, a path, a command or a URL | Untrusted input is bound or validated, not concatenated | Critical |
| Adds or changes a public type or method | Existing callers and serialized forms still work | Important |
| Stores or returns a collection or array | A caller cannot mutate internal state through it | Important |
| Changes `equals`, `hashCode` or a map key type | Both agree, and keys do not mutate while stored | Important |
| Adds an enum constant or sealed subtype | Every `switch`, map and serializer handles it | Important |
| Adds `parallelStream()` or an async stage | The pool is chosen on purpose and no blocking call starves it | Important |
| Handles money or time | `BigDecimal` scale and rounding, and time zone and clock source are explicit | Important |
| Adds a `default` branch or a fallback value | It cannot hide an unexpected input | Important |
