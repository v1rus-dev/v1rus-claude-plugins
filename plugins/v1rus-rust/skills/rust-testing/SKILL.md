---
name: rust-testing
description: |-
  Tests in a Rust project: in-module unit tests, tests/ integration tests, doc tests, fakes behind traits, tokio tests, proptest and insta where they pay off, DB tests, running with cargo test or nextest. Load when writing, running or reviewing Rust tests.
---

# Rust Testing

Short rules for test files: `${CLAUDE_PLUGIN_ROOT}/rules/rust-test.md`. When tests are required at all
is decided by `v1rus-core:v1rus-workflow`, not here.

## Where tests live

| Kind | Location | Sees |
|---|---|---|
| Unit | `#[cfg(test)] mod tests` at the bottom of the same file | private items |
| Integration | `tests/*.rs` of the crate (one binary per file) | public API only |
| Doc tests | ```` ``` ```` blocks in `///` docs of public items | public API; run by `cargo test`, not by nextest |
| HTTP / end-to-end | `tests/` of the api/bin crate, building the router in-process | the whole stack |

## Doubles

- Depend on a trait (port) and write a handwritten fake: a struct with a `Mutex<Vec<_>>` or `HashMap`
  inside. Reuse the project's existing fakes first.
- Mocking crates (`mockall`) only if the project already uses them.
- HTTP handlers: build the `axum::Router` with fakes and drive it with `tower::ServiceExt::oneshot`, no
  bound port. Outbound HTTP: a fake behind the client trait, or `wiremock` if the project has it.
- Time: inject a clock, or paused tokio time.

## Databases

- sqlx: `#[sqlx::test]` gives each test its own database and applies migrations, when the project uses
  sqlx with Postgres; otherwise a container per test binary (`testcontainers`) with unique schemas.
- Never point tests at a shared developer database.

## When the extra tools pay off

- `proptest`: parsers, encoders, invariants over many inputs (round-trip, idempotence).
- `insta`: large structured outputs (rendered JSON, error reports). Review snapshot diffs.
- `criterion` benches: only for performance tasks; not part of verification.

## Running

- Commands come from the project's `CLAUDE.md`. Usual shapes: `cargo test --workspace --all-targets`,
  `cargo nextest run --workspace` when the project uses nextest (then `cargo test --doc` separately for
  doc tests), `-p <crate>` to scope to the changed crate.
- `--locked` in CI-like runs. Never read `target/`; read the console output.
- Naming: `fn <behaviour>_when_<condition>()`, one behaviour per test.
