---
title: "Use AsyncFn Bounds Instead of F: Fn() -> Fut"
impact: MEDIUM
impactDescription: Accepts async closures whose futures borrow the closure's own captured state
tags: [async, closures, generics, rust-2024]
---

# Use AsyncFn Bounds Instead of F: Fn() -> Fut [MEDIUM]

## Description
`AsyncFn`, `AsyncFnMut`, and `AsyncFnOnce` stabilized in Rust 1.85 and express a higher-order async function bound in a single, readable constraint instead of the older two-generic workaround (`F: Fn() -> Fut, Fut: Future<Output = T>`). The old pattern has a real correctness gap, not just a verbosity one: `Fut` is one fixed type that cannot borrow from the closure itself, so a closure that owns its captured state cannot hand out a future that reads that state. Callers work around it by cloning the captures inside every call. `AsyncFn` ties the returned future's lifetime to the borrow of the closure, so higher-order functions that accept retry logic, callbacks, or middleware can take genuine async closures, not just top-level `async fn` items.

## Bad Example
```rust
use std::future::Future;

// Two-generic pattern: Fut cannot borrow from the closure's own captures
async fn retry<F, Fut, T, E>(times: usize, f: F) -> Result<T, E>
where
    F: Fn() -> Fut,
    Fut: Future<Output = Result<T, E>>,
{
    for _ in 0..times {
        if let Ok(v) = f().await {
            return Ok(v);
        }
    }
    f().await
}

async fn example() {
    let prefix = "prefix".to_owned();
    // The closure owns `prefix`; each future needs its own clone
    let _ = retry(3, move || {
        let prefix = prefix.clone();
        async move { Ok::<_, std::io::Error>(format!("{prefix}-data")) }
    })
    .await;
}
```

## Good Example
```rust
// AsyncFn bound: concise, and the future may borrow the closure's captures
async fn retry<F, T, E>(times: usize, f: F) -> Result<T, E>
where
    F: AsyncFn() -> Result<T, E>,
{
    for _ in 0..times {
        if let Ok(v) = f().await {
            return Ok(v);
        }
    }
    f().await
}

async fn example() {
    let prefix = "prefix".to_owned();
    // The closure owns `prefix`; each call's future borrows it, no clone
    let _ = retry(3, async move || {
        Ok::<_, std::io::Error>(format!("{prefix}-data"))
    })
    .await;
}
```

## Notes
- The three variants mirror `Fn`/`FnMut`/`FnOnce` exactly: `AsyncFn` takes `&self` (callable repeatedly, no mutation), `AsyncFnMut` takes `&mut self` (repeatedly, may mutate captured state), `AsyncFnOnce` takes `self` (exactly once, may consume captured state) — apply the same "prefer the least restrictive bound" rule as with the synchronous traits.
- Plain top-level `async fn` items automatically implement `AsyncFn` when their signature matches, so migrating a bound from `F: Fn() -> Fut` to `F: AsyncFn()` doesn't break callers passing ordinary async functions.
- Stable Rust cannot yet bound the future an `AsyncFn` returns as `Send` (`F: AsyncFn() + Send` bounds only the closure). When the result must be spawned on a multi-threaded Tokio runtime, keep the `F: Fn() -> Fut, Fut: Future + Send` form for that function.
- `AsyncFn`, `AsyncFnMut`, and `AsyncFnOnce` are in the prelude of every edition since 1.85, so no import is needed.

## References
- [async-fn-in-trait](async-fn-in-trait.md)
- [async-tokio-runtime](async-tokio-runtime.md)
