# v1rus-rust-embedded

Embedded / `no_std` profile layer. Depends on `v1rus-rust` (and `v1rus-core`).

```
claude plugin install v1rus-rust-embedded@v1rus-dev
```

Applies **per crate**: to crates whose `Cargo.toml` depends on an embedded marker (`esp-hal`,
`esp-backtrace`, `embassy-*`, `cortex-m(-rt)`, `riscv-rt`, `defmt`, `panic-probe`, `embedded-hal`,
... — `PROFILES["embedded"]` in `v1rus-rust/hooks/cargo-hooks.py`).

**Precedence over the core.** The core layer's `rust-std.md` (thiserror/anyhow, `tracing`, tokio) is
scoped with `manifest-none` on the same markers, so it is never injected into an embedded crate; this
layer's `rules/rust-embedded.md` takes its place. `rust.md` (ownership, panics, unsafe, lints) applies to
both. The core hooks also skip `--all-targets` and host tests for these crates.

| Component | Covers |
|---|---|
| `rules/rust-embedded.md` | `no_std`/`no_main`, no std-only crates, small error enums, one panic handler, defmt/esp-println, owned peripherals, embassy static tasks, interrupts, timing and power, memory; also on `.cargo/config.toml` and `memory.x` |
| `skills/rust-embedded` | ESP32 toolchains (Xtensa via espup vs RISC-V on stable), project shape, embassy, drivers over embedded-hal, size and power, build/flash/test, review focus |

ESP32 with esp-hal is the house target; RP2040/STM32/nRF with embassy follow the same rules.

No agents, no commands: see `v1rus-rust`.
