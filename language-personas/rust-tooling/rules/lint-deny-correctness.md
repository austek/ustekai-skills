---
title: Deny clippy::correctness Instead of Warning
impact: CRITICAL
impactDescription: Blocks merges of code clippy has proven is outright wrong, not just stylistically off
tags: [tooling, clippy, correctness, ci]
---

# Deny clippy::correctness Instead of Warning [CRITICAL]

## Description
`clippy::correctness` is the one clippy group that doesn't deal in style or preference — every lint in it flags code that is actually wrong: comparing an expression to itself (`eq_op`), indexing an array past its known length (`out_of_bounds_indexing`), a comparison that is always true or false because of a type's range (`absurd_extreme_comparisons`). Clippy already denies this group by default. The risk is a downgrade: a blanket `-W clippy::all`, a workspace table that lists `correctness = "warn"`, or a copied config can drop these to warnings, which show up in build output but don't stop a merge. Pin the group at `deny` explicitly so a workspace table or copied config cannot weaken it. A `-W clippy::all` in `RUSTFLAGS` still comes after Cargo's `[lints]` and wins; only `#![deny(clippy::correctness)]` at the crate root holds against that.

## Bad Example
```toml
# Cargo.toml — downgrades proven bugs to warnings that are easy to merge by accident.
[lints.clippy]
correctness = "warn"
```

## Good Example
```toml
# Cargo.toml — correctness violations fail the build, not just the linter output.
[lints.clippy]
correctness = { level = "deny", priority = -1 }
```

```rust
#![deny(clippy::correctness)]

fn is_negative(len: usize) -> bool {
    len < 0 // absurd_extreme_comparisons: a hard error, never a warning lost in a CI log
}
```

## Notes
- Set this at the crate root (`#![deny(clippy::correctness)]` in `lib.rs`/`main.rs`) or centrally via `[lints.clippy] correctness = "deny"` in `Cargo.toml` — the `Cargo.toml` form additionally applies without needing the attribute repeated in every crate root of a workspace.
- Pair `deny(correctness)` with `warn` on the `suspicious`, `style`, `complexity`, and `perf` groups rather than denying those too — correctness lints are proven bugs, while the other groups include some lints reasonable teams choose to disable, so denying them removes that flexibility.
- `cargo clippy -- -D warnings` in CI is a coarser hammer that denies everything clippy would otherwise only warn about; `deny(clippy::correctness)` embedded in the source is the more durable choice since it travels with the code rather than depending on the exact CI invocation.
- A correctness lint firing on code that genuinely needs the flagged pattern (rare, but it happens with things like `#[allow(clippy::approx_constant)]` for a domain-specific constant) should be suppressed at the smallest possible scope with a comment explaining why, not by dropping the group to `warn` project-wide.

## References
- [lint-warn-suspicious](lint-warn-suspicious.md)
- [lint-warn-perf](lint-warn-perf.md)
