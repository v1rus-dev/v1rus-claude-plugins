---
paths:
  - "**/*.rs"
---

# Rust Rules

Only what a model gets wrong without a reminder; idiomatic Rust otherwise follows the [API Guidelines](https://rust-lang.github.io/api-guidelines/) and clippy. Async details: `rust-async` skill. Errors: `rust-error-handling` skill. A clearly established project convention wins.

## Ownership — fix the design, not the borrow checker

- Never add `.clone()`, `Rc<RefCell<_>>` or `Arc<Mutex<_>>` just to silence a borrow error. First try: borrow instead of own (`&str`, `&[T]`, `&T` parameters), shorten the borrow's scope, split the struct borrow, return an index/key instead of a reference, or move ownership.
- Take `&str` / `&[T]` / `impl AsRef<_>` in parameters, return owned (`String`, `Vec<T>`). Take ownership only when the function stores or consumes the value.
- A clone that stays is cheap or intentional: `Arc::clone(&x)` spelled out, or a comment why the copy is needed.
- No `'static` bound or `Box::leak` to escape a lifetime problem.

## Panics

- No `unwrap()` / `expect()` on input, I/O, parsing, network or anything a user or peer controls: return an error.
- `expect("why this cannot fail")` only for a true invariant; the message states the invariant. `unwrap()` is fine in tests and in `const`/startup code that must abort.
- No `panic!`, indexing `[i]` or integer overflow on data from outside; use `get`, `checked_*`, `try_from`.

## Errors

- Library / domain crates: typed errors (`thiserror`), one enum per module boundary, variants a caller can match. Binaries and top-level glue: `anyhow` with `.context("what we were doing")`.
- Never `map_err(|_| ...)` that drops the source; keep it as `#[source]` / `#[from]`.
- No `Box<dyn Error>` in a public library API.

## Async

- Never block inside async: no `std::thread::sleep`, blocking file/network I/O, `std::sync::Mutex` held across `.await`, or CPU work over ~100 µs. Use `tokio::time::sleep`, `tokio::fs`, `spawn_blocking`.
- Every `tokio::spawn` has an owner that awaits or aborts the `JoinHandle` (`JoinSet`); no fire-and-forget.
- Futures crossing `spawn` must be `Send`: do not hold an `Rc`, `RefCell` borrow or `MutexGuard` across `.await`.
- `async fn` in a public trait (Rust 1.75+) cannot express a `Send` bound for callers: use `fn ... -> impl Future<Output = T> + Send` or the `trait-variant` crate.

## Types and APIs

- Newtypes for ids and validated values; validate in the constructor (`TryFrom` / `new -> Result`), keep the field private.
- `#[non_exhaustive]` on public enums/structs expected to grow. Derive `Debug` on every public type; never derive `Debug` on a type holding a secret (implement it redacted).
- Prefer `impl Trait`/generics over `dyn Trait` unless heterogeneous storage or compile time demands it.
- `pub(crate)` by default; `pub` only for the crate's intended API.

## Unsafe

- Avoid it. When unavoidable: smallest possible block, a `// SAFETY:` comment proving every precondition, wrapped in a safe API. In edition 2024 `unsafe_op_in_unsafe_fn` warns: use explicit `unsafe {}` inside `unsafe fn`, and `std::env::set_var` is `unsafe`.

## Lints

- `cargo clippy --all-targets -- -D warnings` is a gate. Silence a lint locally with `#[expect(clippy::x, reason = "...")]` (1.81+), never crate-wide `#![allow]`.
- No `println!`/`dbg!` in application code: `tracing` (see `v1rus-logging`).
