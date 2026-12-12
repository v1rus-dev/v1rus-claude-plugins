# v1rus-rust

The Rust layer. Depends on `v1rus-core`.

```
claude plugin install v1rus-rust@v1rus-dev
```

## The stack this layer standardises

| Area | Decision |
|---|---|
| Layout | one Cargo workspace; for a service the crates `domain` / `app` / `infra` / `server`, dependency direction enforced by the crate graph. A small tool may be one crate with the same layers as modules |
| Async | tokio; every task owned (`JoinSet`), cancellation via `CancellationToken`, blocking work in `spawn_blocking` |
| HTTP | axum + tower-http, one `ApiError: IntoResponse`, problem-details error bodies |
| Persistence | sqlx (Postgres), migrations in the infra crate |
| Errors | `thiserror` in library crates, `anyhow` with context in binaries |
| Logging | `tracing` + `tracing-subscriber` |
| Manifests | workspace inheritance of dependencies, package fields and lints; `Cargo.lock` committed; CI with `--locked` |
| Tests | in-module unit tests, `tests/` integration tests, handwritten fakes behind traits, router tests in-process |
| Gate | `cargo fmt --check`, `cargo clippy --all-targets -D warnings`, `cargo test`, optional `cargo deny` |

**No version is pinned anywhere here**: crates are named, versions are resolved by `cargo add` at plan
time through the `v1rus-core:evaluate-dependency` gate.

## What it contains

| Component | Covers |
|---|---|
| `rules/rust.md` | Injected on any `.rs` edit: ownership instead of clone, panic policy, error types, async pitfalls, types and visibility, unsafe, lints |
| `rules/cargo.md` | Injected on `Cargo.toml`, `Cargo.lock`, toolchain, cargo config, `deny.toml`, `clippy.toml`, `rustfmt.toml` |
| `rules/rust-test.md` | Injected on `tests/` and `benches/` files |
| `skills/rust-conventions` | Thin door to `rules/rust.md` for reviews and planning |
| `skills/rust-error-handling` | Error type per layer, keeping sources, HTTP mapping |
| `skills/rust-async` | tokio task ownership, cancellation, blocking work, timeouts, backpressure, shutdown, `Send` in traits |
| `skills/rust-testing` | Test locations, fakes, database tests, proptest/insta, cargo test vs nextest |
| `skills/rust-dependency-intelligence` | Reading the resolved crate's source, docs.rs, versions, RustSec advisories, `cargo tree` |
| `skills/rust-pipeline-profile` | The stack profile for `/feature` and `/bugfix` |
| `skills/rust-mvp-blueprint` | The `/mvp-init` blueprint for an axum + tokio + sqlx service |
| `hooks/hooks.json` + `hooks/path-rules.py` | Delivery of the path-scoped rules |

## What is deliberately absent

**No agents of its own.** Code is written by the main session or `v1rus-core:implementer`, builds and
tests run in `v1rus-core:verifier` with the commands from the project's `CLAUDE.md` and the profile.

**No framework catalogue.** Only the house stack is described; a project on actix-web, diesel or
SeaORM keeps its own choice, and the general rules (errors, async, tests) still apply.

## What stays with the project

Crate names, binaries, Cargo features, the toolchain channel and every command. The plugin carries the
pattern, the project's `CLAUDE.md` carries the names.
