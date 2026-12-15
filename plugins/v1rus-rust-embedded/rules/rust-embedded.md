---
paths:
  - "**/*.rs"
  - "**/.cargo/config.toml"
  - "**/memory.x"
manifest: Cargo.toml
manifest-any:
  - '^\s*(esp-hal|esp-backtrace|esp-println|esp-rtos|esp-wifi|esp-radio|embassy-executor|embassy-time|embassy-rp|embassy-stm32|embassy-nrf|cortex-m|cortex-m-rt|riscv-rt|defmt|panic-probe|panic-halt|rp2040-hal|embedded-hal|embedded-hal-async)\s*[.=]'
  - '^\[.*dependencies\.(esp-hal|esp-backtrace|esp-println|esp-rtos|esp-wifi|esp-radio|embassy-executor|embassy-time|embassy-rp|embassy-stm32|embassy-nrf|cortex-m|cortex-m-rt|riscv-rt|defmt|panic-probe|panic-halt|rp2040-hal|embedded-hal|embedded-hal-async)\]'
---

# Embedded Rust rules (no_std crates)

These **replace** `v1rus-rust` `rust-std.md` (errors, logging, tokio) for this crate; `rust.md`
(ownership, panics, unsafe, lints) still applies. Depth: `rust-embedded` skill. Chip, board, HAL and
runner come from the project's `CLAUDE.md` and `.cargo/config.toml`.

- **`#![no_std]`**, and `#![no_main]` for firmware. No `alloc` unless the project set up a heap
  (`esp-alloc`, `embedded-alloc`); prefer `heapless` collections and fixed-size buffers.
- **No std-only crates**: no `anyhow`, `tracing`, `tokio`, `std::time`. A new dependency must build for
  the target with `default-features = false`; check its `no_std` support before adding it.
- **Errors**: small `enum`s implementing `core::error::Error` (`thiserror` with default features off
  is fine), `defmt::Format` when using defmt. Propagate with `?`; at the top level log and recover or
  reset, never loop silently.
- **Panics**: exactly one panic handler (`esp-backtrace`, `panic-probe`, `panic-halt`); a panic is a
  reset. No `unwrap()` on peripheral, radio or bus results; `expect` only for init-time invariants.
- **Logging**: `defmt` (with `defmt-rtt` / probe-rs) or `esp-println` / `log`, per project; never
  `println!` from std and never formatting large strings in hot or interrupt paths.
- **Peripherals are owned**: taken once at init (`esp_hal::init`, `embassy_*::init`) and moved into the
  task or driver that uses them; no `static mut`. Shared state: `critical_section::Mutex`,
  `embassy_sync` primitives or atomics.
- **Async = embassy**: tasks are `#[embassy_executor::task]` functions with `'static` arguments
  (`StaticCell` / `static_cell::make_static!`), a fixed `pool_size`; no blocking busy-waits in tasks
  (`embassy_time::Timer`), no `.await` inside a critical section.
- **Interrupt handlers** do the minimum (signal, flag, copy) and return.
- **Timing and power**: delays from `embassy_time` or the HAL, never spin loops; sleep when idle;
  watchdog fed only from a healthy path.
- **Memory**: watch stack size (large arrays on the stack overflow silently); keep `static` buffers
  explicit. `.cargo/config.toml` (target, runner, rustflags) and `memory.x` change only deliberately.
