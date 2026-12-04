---
title: Enable clippy::perf to Catch Avoidable Inefficiencies
impact: MEDIUM
impactDescription: Flags allocation and copy patterns that cost real cycles for no correctness benefit
tags: [tooling, clippy, performance, allocations]
---

# Enable clippy::perf to Catch Avoidable Inefficiencies [MEDIUM]

## Description
`clippy::perf` looks for code that spends more CPU or memory than the equivalent, equally-readable alternative would — an unnecessary `.to_string()` before a call that already accepts `impl Into<String>`, a `.contains("x")` string-pattern search where a `char` pattern is faster, a collect-then-iterate that could skip the intermediate `Vec`. None of these are algorithmic problems worth reaching for a profiler over; they're small, mechanical wastes that a reviewer might not notice by eye but that clippy catches instantly and for free on every build. Enabling the group is close to a strict improvement: the suggested fix is nearly always both faster and no less readable than the original.

## Bad Example
```rust
// expect_fun_call: format! allocates a String on every call, even when
// the Option is Some and the message is never used.
let value = config.get("port").expect(&format!("missing key {}", "port"));
```

## Good Example
```rust
let value = config.get("port").unwrap_or_else(|| panic!("missing key {}", "port"));
```

## Notes
- `expect_fun_call` (above) and `or_fun_call` (now in `nursery`, so `perf` does not enable it) share one fix: move work that is only needed on the failure path into a closure, so the success path pays nothing.
- `unnecessary_to_owned` and `redundant_allocation` both point at the same underlying issue from different angles: a value gets copied or boxed a second time when the existing reference or owned value would already satisfy the call site.
- `slow_vector_initialization` flags `Vec::with_capacity(n)` followed by a zero-fill `resize(n, 0)` or `extend(repeat(0).take(n))`; `vec![0; n]` does the same in one step and can use zeroed allocation.
- These lints report real but usually small per-call costs — worth fixing because the fix is nearly free, but not a substitute for profiling before chasing a genuine performance problem in a hot path.

## References
- [lint-warn-complexity](lint-warn-complexity.md)
- [mem-with-capacity](../../rust-coding-standards/rules/mem-with-capacity.md)
- [perf-profile-first](../../rust-coding-standards/rules/perf-profile-first.md)
