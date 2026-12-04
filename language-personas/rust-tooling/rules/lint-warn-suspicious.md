---
title: Enable clippy::suspicious to Catch Likely Bugs
impact: HIGH
impactDescription: Surfaces syntactically-valid code that almost never does what its author intended
tags: [tooling, clippy, suspicious, bugs]
---

# Enable clippy::suspicious to Catch Likely Bugs [HIGH]

## Description
`clippy::suspicious` sits between `correctness` (definitely wrong) and `style` (a matter of taste) — every lint in it flags a pattern that compiles fine and is occasionally intentional, but is wrong often enough that it deserves a second look every time. An assignment like `a =- 1` (assigns `-1`, where `a -= 1` was almost certainly meant), an `else` separated from its `if` by a blank line, or `.map(f).count()` (counts every element, where `.filter(f).count()` was usually meant) are all things a reviewer skimming a diff is likely to read right past. The lint group exists precisely because these patterns look innocuous at a glance and only reveal themselves as bugs when someone traces through the actual operator precedence or semantics.

## Bad Example
```rust
// clippy::suspicious_assignment_formatting: this assigns -1.
a =- 1;
```

## Good Example
```rust
a -= 1;
```

## Notes
- `suspicious_map` catches `.map(f).count()`: the count ignores what `f` returns, so either `filter` was meant or the closure runs for a side effect, which `inspect` states openly.
- Two traps people expect here live elsewhere: operator precedence such as `1 << 4 + 1` (parsed as `1 << (4 + 1)`) is `clippy::precedence` in `clippy::complexity`, and `--x` (double negation, since Rust has no decrement operator) is rustc's own `double_negations` lint since Rust 1.86.
- `suspicious_arithmetic_impl` and `suspicious_op_assign_impl` fire on custom `Add`/`Mul`/etc. implementations that use an operator other than the one being implemented (a `Mul` impl that internally does addition, say) — legitimate in niche cases like reduction-based matrix multiplication, in which case a scoped `#[allow]` with a comment explaining why is the right response rather than disabling the lint.
- Because every lint in this group represents "probably a bug, occasionally not," resist reaching for a blanket `#[allow(clippy::suspicious)]` — silence individual false positives at the smallest scope so the rest of the group keeps doing its job.

## References
- [lint-deny-correctness](lint-deny-correctness.md)
- [lint-warn-style](lint-warn-style.md)
- [lint-warn-complexity](lint-warn-complexity.md)
