# Rust review checklist

For reviewing a diff. Skip what the compiler or Clippy reports. Rules with examples: [SKILL.md](SKILL.md).

| When the diff | Verify | Severity |
|---|---|---|
| Adds or changes `unsafe` | The `SAFETY` comment states invariants that every caller upholds | Critical |
| Adds `unwrap` outside tests | It is not used: see `err-no-unwrap-prod` | Important |
| Adds `unwrap`, `expect`, indexing or slicing outside tests | No input can make it panic | Critical |
| Holds a lock or `RefCell` borrow across `.await` or a callback | No deadlock or double borrow is possible | Critical |
| Uses `select!` or a timeout | A dropped future loses no data and leaves no half-done state | Critical |
| Spawns a task or thread | Its handle is joined or supervised, so panics and errors surface | Important |
| Discards a `Result` with `let _`, `.ok()` or `unwrap_or_default` | The failure is safe to ignore | Important |
| Does arithmetic or `as` casts on external values | Overflow and truncation are handled | Important |
| Adds a channel or queue | It is bounded, or growth is limited elsewhere | Important |
| Blocks inside async code | It uses `spawn_blocking` or an async equivalent | Important |
| Changes a public item of a library | The change is semver compatible | Important |
| Changes a Serde type | Old data still reads, and tagging and defaults are intended | Important |
| Adds a `_` arm on an owned enum | A new variant cannot be silently ignored | Suggestion |
