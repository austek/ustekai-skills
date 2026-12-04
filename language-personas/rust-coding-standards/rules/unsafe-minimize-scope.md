---
title: Keep unsafe Blocks as Small as Possible
impact: HIGH
impactDescription: Isolates exactly which operation needs auditing
tags: [unsafe, scope, rust-2024, review]
---

# Keep unsafe Blocks as Small as Possible [HIGH]

## Description
When an entire function is marked `unsafe fn`, every line inside reads as equally suspect to an auditor, even the arithmetic and bounds checks that are perfectly safe. Shrinking `unsafe` blocks to the minimum necessary isolates exactly which single operation actually violates Rust's safety invariants, which makes review tractable and bugs far easier to spot. Rust 2024 nudges toward the same discipline with `unsafe_op_in_unsafe_fn`: an unsafe operation inside an `unsafe fn` body without its own explicit `unsafe {}` triggers a warning, which becomes an error only when the lint's severity is raised.

## Bad Example
```rust
// Entire body marked unsafe — safe arithmetic, a bounds check, and the
// one actually unsafe dereference all look equally dangerous to a reader.
unsafe fn sum_at(ptr: *const i32, len: usize, index: usize) -> i32 {
    let adjusted_len = len.saturating_sub(1); // safe — but looks unsafe
    assert!(index <= adjusted_len);           // safe — but looks unsafe
    let value = *ptr.add(index);              // the only actually unsafe op
    value + 1
}
```

## Good Example
```rust
// Safe wrapper: the single unsafe operation is clearly isolated.
fn sum_at(values: &[i32], index: usize) -> i32 {
    assert!(index < values.len(), "index out of bounds");
    // SAFETY: the assert above proves index < values.len().
    let value = unsafe { *values.get_unchecked(index) };
    value + 1
}

/// # Safety
///
/// `ptr` must be valid for reads for `len` bytes and properly aligned.
pub unsafe fn process(ptr: *const u8, len: usize) -> Vec<u8> {
    let mut result = Vec::with_capacity(len); // safe — outside any unsafe block
    for i in 0..len {
        // SAFETY: caller guarantees ptr is valid for len bytes; i < len.
        let byte = unsafe { *ptr.add(i) };
        result.push(byte);
    }
    result
}
```

## Notes
- Under Rust 2024's `unsafe_op_in_unsafe_fn`, even inside an `unsafe fn`, each unsafe operation needs its own `unsafe {}` block — the lint is warn-by-default in the 2024 edition, so add `#![deny(unsafe_op_in_unsafe_fn)]` to make it a hard error.
- A safe wrapper function around one small `unsafe {}` block is almost always preferable to exposing the whole function as `unsafe fn`, but only when the wrapper's own signature and checks establish every precondition. A safe `fn` that takes a raw pointer and dereferences it is unsound: take a reference or slice instead, or keep it `unsafe fn` with a `# Safety` section.
- Every small unsafe block still needs its own `// SAFETY:` comment explaining why that specific operation is sound at that call site.
- A single block covering multiple lines is acceptable only when every line shares the exact same precondition and separating them would just repeat the identical justification — otherwise, split it.

## References
- [unsafe-safety-comment](unsafe-safety-comment.md)
- [unsafe-send-sync-manual](unsafe-send-sync-manual.md)
