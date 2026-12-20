---
name: rust-new
description: |-
  Scaffold a Rust project or a new workspace crate by profile (backend, cli, lib, android, embedded): cargo new, workspace inheritance, toolchain, lints, deny.toml, the profile's minimal skeleton. Use for /rust-new or "new crate". A full MVP app goes through /mvp-init (rust-mvp-blueprint).
---

# New Rust project or crate

Ask nothing the repo answers: an existing workspace decides the layout, its `CLAUDE.md` the names.
Profile from the request; if it is unclear, pick the narrowest (`lib`) and log an `ASSUMPTION`.

## 1. Where it goes

- **Existing workspace**: `cargo new --lib crates/<name>` (or `--bin`), add it to `[workspace] members`
  if the glob does not cover it, inherit `version`/`edition`/`rust-version`/`license` via
  `[package] x.workspace = true` and `[lints] workspace = true`, dependencies via `{ workspace = true }`.
- **New project**: `git init` if needed; a single crate for one binary or library; a virtual workspace
  (`members = ["crates/*"]`, `resolver = "3"`) from the second crate on.

## 2. Common skeleton (new project)

| File | Content |
|---|---|
| `rust-toolchain.toml` | stable channel the team uses, `components = ["rustfmt", "clippy"]` (+ targets for android/embedded) |
| `Cargo.toml` | edition 2024, `rust-version` = the toolchain in use, `[workspace.lints]`: `rust.unsafe_code = "forbid"` (not for FFI/embedded), `clippy.unwrap_used = "warn"`, `clippy.expect_used = "warn"` |
| `deny.toml` | `cargo deny init`, then licenses allow-list from the project's policy (only if `cargo-deny` is available; otherwise list it as a follow-up) |
| `.gitignore` | `/target` |
| CI hint in `CLAUDE.md` | the gate commands from `rust-pipeline-profile` § Verification |

Every dependency: `cargo add` after `v1rus-core:evaluate-dependency`; no version from memory.

## 3. Profile minimum

| Profile | Minimal working skeleton | Detail |
|---|---|---|
| lib | `src/lib.rs` with one documented `pub` function and a doc test; `publish = false` unless it ships to a registry | `rust-lib-api` |
| cli | `clap` derive `Cli` in `main.rs`, logic in `lib.rs`, `main -> anyhow::Result<()>`, tracing to stderr | `${CLAUDE_PLUGIN_ROOT}/rules/rust-cli.md` |
| backend | axum + tokio server with health route, typed config, tracing, graceful shutdown | `v1rus-rust-backend:rust-backend` |
| android | `crate-type = ["cdylib", "staticlib"]` / `lib`, one uniffi-exported function, cargo-ndk build | `v1rus-rust-android:rust-android` |
| embedded | `#![no_std] #![no_main]`, HAL entry point, panic handler, `.cargo/config.toml` target + runner | `v1rus-rust-embedded:rust-embedded` |

For backend, android and embedded load the layer's skill; if the layer is not installed, say so, give
`claude plugin install <layer>@v1rus-dev`, and scaffold only the common part.

## 4. Done when

`cargo fmt --check`, `cargo clippy --all-targets -- -D warnings` and `cargo test` pass on the new crate
(embedded: `cargo build` for the target), and the project `CLAUDE.md` lists the new crate and its
commands.
