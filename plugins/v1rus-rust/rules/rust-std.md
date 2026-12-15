---
paths:
  - "**/*.rs"
manifest: Cargo.toml
manifest-none:
  - '^\s*(esp-hal|esp-backtrace|esp-println|esp-rtos|esp-wifi|esp-radio|embassy-executor|embassy-time|embassy-rp|embassy-stm32|embassy-nrf|cortex-m|cortex-m-rt|riscv-rt|defmt|panic-probe|panic-halt|rp2040-hal|embedded-hal|embedded-hal-async)\s*[.=]'
  - '^\[.*dependencies\.(esp-hal|esp-backtrace|esp-println|esp-rtos|esp-wifi|esp-radio|embassy-executor|embassy-time|embassy-rp|embassy-stm32|embassy-nrf|cortex-m|cortex-m-rt|riscv-rt|defmt|panic-probe|panic-halt|rp2040-hal|embedded-hal|embedded-hal-async)\]'
---

# Rust rules (std crates: errors, logging, async)

Not for embedded crates: `v1rus-rust-embedded` replaces this file there.

## Errors

- Library and domain crates: `thiserror` enums, one per module boundary, variants a caller acts on
  differently; "everything else" is one opaque variant. No `anyhow` and no `Box<dyn Error>` in a library
  API.
- Binaries and top-level glue: `anyhow::Result` with `.context("what we were doing")` at each I/O step.
- Never drop the source: no `map_err(|_| ...)`, no `e.to_string()` into another error; use `#[from]` /
  `#[source]`.

## Logging

- `tracing` (`info!`, `#[instrument(skip(secrets))]`), never `println!`/`eprintln!` for diagnostics.
  Exception: a CLI's user-facing output (`rust-cli` rule). Fields over interpolated strings.
- Log an error once, where it is handled, not at every `?`.

## Async (tokio)

- Never block an async worker: no `std::thread::sleep`, blocking file/network I/O or CPU work over
  ~100 µs; use `tokio::time`, `tokio::fs`, `spawn_blocking` (or rayon for CPU-bound batches).
- No `std::sync::MutexGuard`, `RefCell` borrow or `Rc` held across `.await`: scope the guard in a block,
  or use `tokio::sync::Mutex` only when the lock really must span an await.
- Futures given to `tokio::spawn` are `Send + 'static`; a `Send` error means something non-`Send` lives
  across an `.await`: move it out, do not wrap it in `Arc<Mutex<_>>`.
- Every spawned task has an owner (`JoinSet`, a stored `JoinHandle`) and a cancellation path; no
  fire-and-forget. Every outbound call has a timeout. Bounded channels unless an unbounded one is argued.
- Public traits with `async fn` cannot promise `Send` to callers: declare
  `fn op(&self) -> impl Future<Output = T> + Send`. Depth: `rust-async` skill.
