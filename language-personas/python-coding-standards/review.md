# Python review checklist

For reviewing a diff. Skip what the repo's linters and type checker report. Rules with examples: [SKILL.md](SKILL.md).

| When the diff | Verify | Severity |
|---|---|---|
| Catches an exception | It is handled, re-raised with its original traceback, or translated with `from`; no unexpected failure reads as success; an intentional degraded fallback is observable and documented (a documented absent optional resource is not degraded) | Critical |
| Builds SQL, a path, a shell command or a URL | Untrusted input is bound or validated, with no `shell=True` on it | Critical |
| Loads `pickle`, `yaml.load`, `eval` or an archive | The source is trusted, or a safe loader and path check are used | Critical |
| Adds a mutable default or module-level state | Calls and requests cannot leak state into each other | Important |
| Calls blocking code in `async def` | It does not block the event loop | Important |
| Creates a task | A reference is kept and its exception is observed | Important |
| Runs tasks with `gather` | One failure does not leave the others running unnoticed | Important |
| Opens a file, client, lock or process | `with` or `finally` releases it on every path | Important |
| Takes external data | It is validated before use | Important |
| Tests truthiness of an optional value | `0`, `""` and empty collections are not treated as missing | Important |
| Iterates a generator or iterator twice | The second pass is not silently empty | Important |
| Changes a public signature or return shape | Existing callers still work | Important |
