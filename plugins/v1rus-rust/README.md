# v1rus-rust

The Rust core layer. Depends on `v1rus-core`; it is the base for the profile layers
`v1rus-rust-backend`, `v1rus-rust-android` and `v1rus-rust-embedded`.

```
claude plugin install v1rus-rust@v1rus-dev            # any Rust project
claude plugin install v1rus-rust-backend@v1rus-dev    # + axum/tokio/sqlx services (pulls v1rus-rust)
claude plugin install v1rus-rust-android@v1rus-dev    # + Rust core behind an Android app (pulls v1rus-android too)
claude plugin install v1rus-rust-embedded@v1rus-dev   # + no_std firmware: embassy, esp-hal
```

## Profiles are per crate

A Rust workspace often mixes kinds of crates: a server, a CLI, a shared library, an FFI bridge. Each
crate gets the rules of **its own** profile, decided by its own `Cargo.toml`:

| Profile | Marker in the crate's `Cargo.toml` | Rules from |
|---|---|---|
| every crate | | `rules/rust.md` |
| std (not embedded) | no embedded marker | `rules/rust-std.md` (errors, `tracing`, tokio) |
| cli | `clap`, `argh`, `lexopt` | `rules/rust-cli.md` |
| lib | `src/lib.rs`, not `publish = false`, not `cdylib`/`staticlib` | `rules/rust-lib.md` |
| backend | `axum`, `actix-web`, `tonic`, `sqlx`, `sea-orm`, `diesel`, ... | `v1rus-rust-backend` |
| android | `uniffi`, `jni`, `ndk`, `android_logger` | `v1rus-rust-android` |
| embedded | `esp-hal`, `embassy-*`, `cortex-m`, `defmt`, `embedded-hal`, ... | `v1rus-rust-embedded`, which replaces `rust-std.md` |
| desktop (`tauri`), wasm (`wasm-bindgen`) | | no layer yet: core rules only |

The mechanism is the shared `path-rules.py` hook: a rule's frontmatter may carry `manifest: Cargo.toml`
plus `manifest-any` / `manifest-none` / `manifest-files`, checked against the nearest manifest above
the edited file. A profile layer's rule therefore never fires in a crate of another profile, and
several layers work side by side in one workspace. The marker lists live in `hooks/cargo-hooks.py`
(`PROFILES`); `tests/test_cargo_hooks.py` keeps every rule's regexes equal to them.

**Which layers a project needs.** At session start `hooks/cargo-hooks.py` lists every Cargo package
with its profile and names the layers those profiles need. The model checks its skill list and, if a
layer is missing, gives the developer the install command once. Nothing is installed or enabled
automatically: like the Kotlin family, a layer is installed by the developer (or listed in the
project's `.claude/settings.json` `enabledPlugins`, which `/mvp-init` writes).

## Hooks

| Event | What |
|---|---|
| SessionStart | path-rules overrides report; the crate-profile report above |
| PreToolUse | path-scoped rules before a write |
| PostToolUse (Write/Edit of `.rs` or `Cargo.toml`) | marks the owning package as changed; runs nothing, so an edit never waits for the compiler |
| Stop | for packages changed in the session: `cargo clippy -- -D warnings`, then `cargo nextest run` (fallback `cargo test`; no tests for embedded crates). Failure blocks the stop once with the output; it re-runs only after the packages change again (file fingerprint, so shell writes count), at most 3 times, and releases when the model stops again without changing them (an intended red step). No clippy component: lint skipped |

A package written only through shell commands is not marked changed: PostToolUse sees Write/Edit.
The gate is off in the sessions of a mission: the runner builds after each step, and the suite at the end of a
milestone runs clippy and all tests. `V1RUS_RUST_HOOKS=0` turns it off everywhere; `V1RUS_RUST_GATE_TIMEOUT`
(default 300 s) bounds it. A timeout gives no verdict and never blocks. Cargo runs a project's
`build.rs` and proc macros in any build, this gate included: turn it off in a repository you do not trust.

`.lsp.json` registers `rust-analyzer` (from `PATH`; `rustup component add rust-analyzer`) for Claude
Code's code intelligence.

## Skills

| Skill | Covers |
|---|---|
| `rust-conventions` | Door to the rule files by crate profile + the review checklist (stands in for a reviewer agent) |
| `rust-error-handling` | Error type per layer, keeping sources, where errors are mapped and logged |
| `rust-async` | tokio task ownership, cancellation, blocking work, timeouts, backpressure, shutdown, `Send` |
| `rust-testing` | Test locations, fakes, database tests, proptest/insta, cargo test vs nextest |
| `rust-deps` | `/v1rus-rust:rust-deps`: advisories, licenses, unused, duplicates, outdated; crate ground truth |
| `rust-fix` | `/v1rus-rust:rust-fix`: fmt → check → clippy → tests loop to green without suppressing |
| `rust-new` | `/v1rus-rust:rust-new`: a project or workspace crate by profile |
| `rust-lib-api` | semver, `cargo semver-checks`, features, docs and doc tests, MSRV |
| `rust-pipeline-profile` | The stack profile for `/feature` and `/bugfix`, with per-crate profiles |
| `rust-mvp-blueprint` | The `/mvp-init` blueprint for an axum + tokio + sqlx service |

"Check" is `/v1rus-core:check`: it reads the verification order from `rust-pipeline-profile`.

## What is deliberately absent

**No agents or commands.** Like every stack layer: code is written by the main session or
`v1rus-core:implementer`, builds run in `v1rus-core:verifier`, reviews in `v1rus-core:reviewer` with the
`rust-conventions` checklist. User-invocable work is a skill (`/v1rus-rust:<skill>`).

**No framework catalogue.** The house stack is described; a project on other crates keeps its choice and
the general rules still apply.

## What stays with the project

Crate names, binaries, Cargo features, targets, the toolchain channel and every command. The plugin
carries the pattern, the project's `CLAUDE.md` carries the names.
