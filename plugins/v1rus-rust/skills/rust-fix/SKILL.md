---
name: rust-fix
description: |-
  Loop until a Rust crate is green: cargo fmt, cargo check, clippy -D warnings, tests, fixing compiler and clippy errors one root cause at a time without suppressing them. Use for /rust-fix, "make it compile", "fix clippy", or after a large Rust change.
---

# Rust fix loop

Drives the crate(s) the change touched to green. Scope with `-p <crate>` (or `--manifest-path`) while
iterating; the whole workspace once at the end. Commands and feature sets come from the project's
`CLAUDE.md` when it lists them.

## Loop

1. `cargo fmt --all`.
2. `cargo check --all-targets --message-format=short` (embedded crates: without `--all-targets`, with
   the project's target). Fix **the first error** only, then re-run: later errors are often
   consequences of the first.
3. Clean → `cargo clippy --all-targets --message-format=short -- -D warnings`. Try
   `cargo clippy --fix --allow-dirty` only on a tree whose changes are all yours, then review its diff.
4. Clean → tests: `cargo nextest run` if the project uses it (plus `cargo test --doc`), else
   `cargo test`; a failing test is read, not rewritten to pass.
5. Repeat. Stop and report after **5 rounds without progress** (same error count or the same error
   back), with the remaining errors and your best hypothesis.

## How to fix, not hide

- Borrow and lifetime errors: change ownership or the borrow's scope (rules in
  `${CLAUDE_PLUGIN_ROOT}/rules/rust.md`); never `.clone()`, `Arc<Mutex<_>>` or `'static` to make one go
  away.
- Type errors against a crate API: check the resolved version's real signature (`rust-deps` skill)
  instead of guessing; a missing item is often a missing feature.
- `Send` errors across `.await`: find what non-`Send` value lives across the await and drop or scope it.
- Clippy: fix the code. `#[expect(clippy::x, reason = "...")]` only for a real false positive, on the
  item, with the reason. Never a crate-wide `allow`, never `#[allow(warnings)]`, never lower the lint
  level in `Cargo.toml` or CI.
- Tests: never delete, `#[ignore]` or weaken an assertion to go green; if the test is wrong, say why.

## Report

`RUST-FIX: GREEN | STUCK`, rounds run, what was fixed (one line per root cause), what remains with the
real compiler output.
