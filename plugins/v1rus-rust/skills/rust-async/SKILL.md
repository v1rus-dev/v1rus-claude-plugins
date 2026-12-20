---
name: rust-async
description: |-
  Tokio async rules: task ownership with JoinSet, cancellation and CancellationToken, spawn_blocking for blocking/CPU work, timeouts, channels and backpressure, graceful shutdown, Send futures. Load when writing or reviewing async Rust, spawning tasks or adding shutdown.
---

# Rust Async (tokio)

The short rules are in `${CLAUDE_PLUGIN_ROOT}/rules/rust-std.md` § Async. This skill is the detail. Embedded async (embassy) is `v1rus-rust-embedded:rust-embedded`, not this.

## Task ownership

- Every spawned task has an owner. Groups of tasks: `tokio::task::JoinSet`; the owner `join_next()`s
  them and decides what a failure means. A dropped `JoinHandle` detaches the task — that is a leak, not
  a cancellation.
- Check `JoinError::is_panic()` when joining: a panicked task must surface, not vanish.
- Prefer structured concurrency (`tokio::join!`, `try_join!`, `JoinSet`) over a bare `tokio::spawn`
  when the work belongs to one request.

## Cancellation

- Dropping a future cancels it at its next `.await`. Code between awaits must leave state consistent:
  no "half-written" state across an `.await` in a `select!` branch.
- In `tokio::select!`, use only cancel-safe operations in looping branches (tokio's docs list them per
  method); keep a non-cancel-safe future pinned outside the loop.
- Long-running workers take a `tokio_util::sync::CancellationToken` (crate `tokio-util`) and select on
  `token.cancelled()`; child tokens per subtask.

## Blocking and CPU work

- Blocking I/O or a blocking library call → `tokio::task::spawn_blocking`.
- CPU-heavy work (hashing passwords, compression, big parsing) → `spawn_blocking` or a dedicated
  `rayon` pool; never on the async worker threads.
- `std::sync::Mutex` is fine for short, never-awaited critical sections; across `.await` use
  `tokio::sync::Mutex` or restructure (message passing).

## Timeouts and backpressure

- Every outbound call (HTTP, DB, queue) has a timeout: `tokio::time::timeout` or the client's own.
- Bounded channels (`mpsc::channel(n)`) by default; an unbounded channel needs a written reason.
- Limit concurrency with `Semaphore` or `buffer_unordered(n)`, not by spawning one task per item.

## Graceful shutdown

- `main` listens for SIGTERM and Ctrl-C (`tokio::signal`), cancels the root token, lets the server stop
  accepting (`axum::serve(...).with_graceful_shutdown(...)`), then waits for workers with a deadline.
- Flush telemetry (tracing exporters) last.

## Send and traits

- A future passed to `tokio::spawn` must be `Send + 'static`: move owned data in, clone `Arc`s before
  the `async move` block.
- `async fn` in traits works since Rust 1.75, but callers cannot add a `Send` bound to a public trait's
  `async fn`; declare `fn op(&self) -> impl Future<Output = T> + Send` or use the `trait-variant` crate.
  `dyn` dispatch of async traits still needs boxing (`async-trait` or a manual boxed future).

## Testing

`#[tokio::test]`; time logic with `#[tokio::test(start_paused = true)]` and `tokio::time::advance`. See
`rust-testing`.
