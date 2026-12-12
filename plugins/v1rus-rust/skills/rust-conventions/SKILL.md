---
name: rust-conventions
description: |-
  v1rus Rust conventions a model omits by default: borrow instead of clone, unwrap/expect policy, typed errors vs anyhow, no blocking in async, Send bounds, unsafe with SAFETY, clippy gate. Load when writing or reviewing Rust outside an edit (the rule is injected on edit).
---

# Rust Conventions

The full rulebook is `${CLAUDE_PLUGIN_ROOT}/rules/rust.md` — **read it** before writing or reviewing
non-trivial Rust. It is the single source: the same file is injected by this plugin's `path-rules` hook
before any `.rs` edit, so it may already be in context. Read it directly when reviewing, since a review
triggers no injection. Manifests: `${CLAUDE_PLUGIN_ROOT}/rules/cargo.md`; tests:
`${CLAUDE_PLUGIN_ROOT}/rules/rust-test.md`.

The rules most often violated:

- **A `.clone()` or `Arc<Mutex<_>>` added to silence the borrow checker.** Borrow, shorten the borrow or
  restructure first.
- **`unwrap()` on anything a user or peer controls.** Return an error; `expect` only states an invariant.
- **An error that loses its source** (`map_err(|_| ...)`), or `anyhow` in a library API.
- **Blocking inside async**, or a `MutexGuard`/`RefCell` borrow held across `.await`.
- **A lint silenced crate-wide** instead of a local `#[expect(..., reason = "...")]`.

Related: `rust-error-handling`, `rust-async`, `rust-testing`, and `rust-dependency-intelligence` before
coding against a crate's API.
