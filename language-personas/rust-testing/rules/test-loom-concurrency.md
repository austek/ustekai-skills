---
title: Model-Check Concurrent Code with Loom
impact: HIGH
impactDescription: Systematically explores thread interleavings, not just the ones your scheduler happened to hit
tags: [testing, concurrency, loom, atomics, correctness]
---

# Model-Check Concurrent Code with Loom [HIGH]

## Description
Hammering a lock-free structure with real OS threads a million times over only tells you that whatever interleaving your scheduler happened to pick on that run didn't trigger a bug — the specific ordering that would have broken things may simply never have occurred to the scheduler. `loom` sidesteps the scheduler entirely by substituting its own simulated versions of `AtomicBool`, `Mutex`, `thread::spawn`, and the rest, then systematically exploring the orderings and memory reorderings it models for a given piece of code. A passing loom run covers every schedule loom explores, not a sample of however many an OS scheduler happened to produce in a fixed amount of wall-clock time, which is the reason Tokio leans on it to check its own internal atomics and channels rather than trusting stress tests alone.

## Bad Example
```rust
// Passing a million iterations proves nothing about interleavings the
// scheduler never happened to try.
#[test]
fn stress_test_flag() {
    use std::sync::{atomic::{AtomicBool, Ordering}, Arc};
    let flag = Arc::new(AtomicBool::new(false));
    for _ in 0..1_000_000 {
        let flag = Arc::clone(&flag);
        std::thread::spawn(move || flag.store(true, Ordering::Relaxed));
    }
}
```

## Good Example
```rust
// src/slot.rs — swap in loom's instrumented types only when model-checking.
#[cfg(loom)]
use loom::sync::atomic::{AtomicBool, Ordering};
#[cfg(not(loom))]
use std::sync::atomic::{AtomicBool, Ordering};

#[cfg(loom)]
use loom::sync::atomic::AtomicUsize;
#[cfg(not(loom))]
use std::sync::atomic::AtomicUsize;

pub struct Slot {
    value: AtomicUsize,
    ready: AtomicBool,
}

impl Slot {
    pub fn new() -> Self {
        Self { value: AtomicUsize::new(0), ready: AtomicBool::new(false) }
    }
    pub fn publish(&self, v: usize) {
        self.value.store(v, Ordering::Relaxed);
        self.ready.store(true, Ordering::Release);
    }
    pub fn read(&self) -> Option<usize> {
        self.ready.load(Ordering::Acquire).then(|| self.value.load(Ordering::Relaxed))
    }
}

#[cfg(loom)]
mod tests {
    use super::Slot;
    use loom::sync::Arc;

    #[test]
    fn a_reader_that_sees_ready_sees_the_value() {
        loom::model(|| {
            let slot = Arc::new(Slot::new());
            let writer = {
                let slot = Arc::clone(&slot);
                loom::thread::spawn(move || slot.publish(42))
            };
            // Reads while the writer may still run. Release/Acquire on `ready` rules out Some(0);
            // weaken either to Relaxed and loom finds the run that sees it.
            assert!(matches!(slot.read(), None | Some(42)));
            writer.join().unwrap();
        });
    }
}
```

## Notes
- Gate the swap behind `#[cfg(loom)]` / `#[cfg(not(loom))]` so production builds always link `std`'s real atomics, and only a dedicated `RUSTFLAGS="--cfg loom" cargo test` run pulls in loom's simulated versions. Declare the cfg with `[lints.rust] unexpected_cfgs = { level = "warn", check-cfg = ['cfg(loom)'] }` so normal builds don't warn on it.
- Under `--cfg loom`, every ordinary test that touches the swapped types also runs on loom's atomics outside `loom::model` and panics. Gate those tests with `#[cfg(not(loom))]`, or filter the loom run to the loom tests: `RUSTFLAGS="--cfg loom" cargo test --release --lib slot::tests`.
- Loom does not model every behavior the C11 memory model allows (some `Relaxed` and `SeqCst` fence cases), so a passing loom run is strong evidence, not proof. Read shared state while the writer thread is still running; a read after `join()` only checks the happens-before that `join` already provides.
- Keep each `loom::model` closure small — loom explores every legal schedule, and the number of schedules grows combinatorially with the number of threads and atomic operations in the closure, so a large model can take an impractically long time to finish.
- `loom::model(|| { ... })` is the entry point; loom repeatedly re-runs the closure under different orderings internally, so a single call to it already covers the whole search.
- Loom only verifies conformance to the C11 memory model it simulates — it will not catch a purely logical bug that has nothing to do with thread interleaving, so keep ordinary unit tests for that.

## References
- [conc-atomic-ordering](../../rust-coding-standards/rules/conc-atomic-ordering.md)
- [test-criterion-bench](test-criterion-bench.md)
