---
name: rust-conventions
description: |-
  v1rus Rust rules and the Rust review checklist: unwrap/expect, clones and Arc<Mutex> against the borrow checker, unsafe without SAFETY, blocking in async, leaked types in a public API, errors, lints. Load to review or plan Rust; rules are injected on edit anyway.
---

# Rust conventions

The rulebooks are files in this plugin, injected per crate before an edit (by the crate's own
`Cargo.toml`). A review or a plan triggers no injection, so **read the ones that match the crate**:

| Crate | Rules |
|---|---|
| every crate | `${CLAUDE_PLUGIN_ROOT}/rules/rust.md` |
| std crates (not embedded) | `${CLAUDE_PLUGIN_ROOT}/rules/rust-std.md` |
| depends on clap | `${CLAUDE_PLUGIN_ROOT}/rules/rust-cli.md` |
| publishable `src/lib.rs` | `${CLAUDE_PLUGIN_ROOT}/rules/rust-lib.md` |
| `Cargo.toml`, toolchain, deny/clippy/rustfmt config | `${CLAUDE_PLUGIN_ROOT}/rules/cargo.md` |
| `tests/`, `benches/` | `${CLAUDE_PLUGIN_ROOT}/rules/rust-test.md` |

Profile layers add their own (`v1rus-rust-backend`, `v1rus-rust-android`, `v1rus-rust-embedded`); for
their crates the layer's rule wins over the files above.

## Review checklist

This layer ships no reviewer agent: `v1rus-core:reviewer` and `/v1rus-core:review` do the review, and
whoever briefs them passes this list. Report each hit with `file:line`, the rule, the fix.

1. **Panics on external data**: `unwrap`/`expect` outside tests without a stated invariant; indexing,
   slicing or arithmetic on input.
2. **Borrow-checker workarounds**: a `.clone()`, `Rc<RefCell>`, `Arc<Mutex>`, `'static` or `Box::leak`
   added where a borrow or an ownership change works; a new lifetime parameter on a long-lived struct.
3. **`unsafe`** without a `// SAFETY:` comment proving its preconditions, or spread outside the
   module that owns the crate's unsafe code.
4. **Async**: blocking calls in async code, a guard or `RefCell` borrow across `.await`, a spawned
   task without an owner, an outbound call without a timeout, an unbounded channel without a reason.
5. **Public API leaks**: a dependency's type, `anyhow` or `Box<dyn Error>` in a `pub` signature;
   `pub` fields or exhaustive enums that will grow; a `pub` item that should be `pub(crate)`.
6. **Errors** that lose their source, stringified errors, an error logged at every layer.
7. **Hygiene**: `println!`/`dbg!` instead of `tracing`, crate-wide `#![allow]`, `todo!()`, a new
   dependency that did not pass `evaluate-dependency`, `Cargo.lock` edited by hand.

Related: `rust-error-handling`, `rust-async`, `rust-testing`, `rust-deps`, `rust-lib-api`.
