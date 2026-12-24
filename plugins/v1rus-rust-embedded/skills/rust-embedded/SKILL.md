---
name: rust-embedded
description: |-
  Embedded Rust (no_std): esp-hal on ESP32 (Xtensa vs RISC-V toolchains, espflash), embassy executors and static tasks, peripherals and shared state, defmt logging, memory and size, flashing, and host vs on-target testing. Load when writing, building or reviewing firmware or a no_std driver crate.
---

# Embedded Rust

Rules injected on edit: `${CLAUDE_PLUGIN_ROOT}/rules/rust-embedded.md` (replaces the std rules of
`v1rus-rust`). HAL APIs move fast between releases: read the resolved version's docs and examples
(`v1rus-rust:rust-deps`, the esp-hal / embassy book for that version) before writing against them.
Chip, board, pins and commands come from the project's `CLAUDE.md`.

## Toolchains (ESP32)

| Chip family | Target | Toolchain |
|---|---|---|
| ESP32, ESP32-S2, ESP32-S3 (Xtensa) | `xtensa-esp32*-none-elf` | the `esp` channel installed by `espup` (`rust-toolchain.toml` `channel = "esp"`) |
| ESP32-C2/C3/C6/H2 (RISC-V) | `riscv32imc-` / `riscv32imac-unknown-none-elf` | stable + `rustup target add` |

`espup`, `espflash` or `probe-rs` missing: say so and give the install command for the developer's own
terminal; never install toolchains unasked. A new ESP project starts from the official generator
(`esp-generate`) rather than a hand-written skeleton.

## Project shape

```
.cargo/config.toml   target, runner (espflash flash --monitor | probe-rs run --chip <chip>), rustflags
rust-toolchain.toml  channel + target(s) + rust-src where build-std is used
src/bin/main.rs      #![no_std] #![no_main]; init → spawn tasks
src/lib.rs           drivers and logic, as hardware-independent as possible (traits from embedded-hal)
```

Hardware-independent logic (protocols, parsers, state machines) lives in a crate or module that builds
for the host too, so it can be tested with plain `cargo test`.

## embassy

- One executor entry (`#[esp_rtos::main]`, `#[embassy_executor::main]` or what the HAL version
  documents). Tasks are free functions with `'static` arguments; create statics with `StaticCell`.
- Channels, signals and mutexes from `embassy_sync`, sized at compile time; pick the raw mutex kind
  by who shares it (`CriticalSectionRawMutex` across interrupts/cores, `NoopRawMutex` within one
  executor).
- `select`/`join` from `embassy_futures`; timeouts with `embassy_time::with_timeout`.
- Wi-Fi/BLE (`esp-radio` / the radio crate of the HAL version) need a heap and their own init order;
  copy it from the version's examples, not memory.

## Peripherals and drivers

Take peripherals once, split pins and buses at init, hand each owner its part. Drivers are generic over
`embedded-hal` / `embedded-hal-async` traits so they are testable with a mock bus
(`embedded-hal-mock` if the project uses it). A shared bus goes through `embassy-embedded-hal` shared
bus types, not `static mut`.

## Memory, size, power

- Release profile: `opt-level = "s"` or `"z"`, `lto = "fat"`, `codegen-units = 1`, `debug = 2` kept for
  defmt/backtraces (not flashed). Dev profile with `opt-level` ≥ 1 when timing matters.
- Check size after a change (`espflash` prints it; `cargo size` / `cargo bloat` if installed); report a
  significant growth.
- Stack: large buffers go to `static` (via `StaticCell`) rather than task stacks.
- Idle in `await`, not loops; light/deep sleep per the project's power design.

## Build, flash, verify

- `cargo build --release` for the configured target is the compile gate; clippy without
  `--all-targets`. `cargo run --release` flashes via the runner: only with a board attached and the
  developer's consent; otherwise report "built, not flashed".
- Tests: host tests for the hardware-independent crate; on-target tests with `embedded-test` (probe-rs
  runner) or `defmt-test` only when the project has them and a board is attached.

## Review focus

`static mut`, peripherals stolen (`steal()`) outside init, blocking delays in tasks, work in interrupt
handlers, unbounded loops without `await`, `alloc` sneaking in through a dependency, panics on bus
errors, missing watchdog feeding, secrets (Wi-Fi credentials) in source instead of build-time config.
