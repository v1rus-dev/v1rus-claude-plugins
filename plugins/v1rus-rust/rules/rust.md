---
paths:
  - "**/*.rs"
---

# Rust rules (every crate)

Only what a model gets wrong without a reminder; the rest is clippy and the API Guidelines. A clearly
established project convention wins. A rule from a profile layer (backend, android, embedded) overrides
this file for its crates.

## Ownership: fix the design, not the borrow checker

- Never add `.clone()`, `Rc<RefCell<_>>` or `Arc<Mutex<_>>` just to silence a borrow error. First:
  borrow instead of own, shorten the borrow, split the struct borrow, return an index/key instead of a
  reference, or move ownership. A clone that stays is cheap or intentional (`Arc::clone(&x)` spelled out).
- Parameters take `&str`, `&[T]`, `&T` or `impl AsRef<_>`; return owned values. Take ownership only to
  store or consume.
- No new named lifetimes on structs unless the struct is a short-lived view; an owned field is usually
  right. No `'static` bound or `Box::leak` to escape a lifetime error.

## Panics

- No `unwrap()` / `expect()` in production code on anything a user, peer, file or network controls.
- `expect("<invariant>")` only for an invariant you can state; the message states it. `unwrap()` is fine
  in tests, examples and build scripts.
- No indexing `[i]`, slicing or unchecked arithmetic on external data: `get`, `checked_*`, `try_from`.

## Types and visibility

- Newtypes for ids and validated values; validate in `TryFrom`/`new -> Result`, keep the field private.
- `pub(crate)` by default; `pub` only for the crate's intended API.
- `Debug` on public types, but a type holding a secret implements a redacted `Debug` by hand.
- Generics / `impl Trait` over `dyn Trait` unless storage is heterogeneous or compile time demands it.

## Unsafe

- Avoid it. When unavoidable: the smallest block, a `// SAFETY:` comment proving every precondition
  right above it, wrapped in a safe API, ideally in one module that owns all `unsafe` of the crate.
- Edition 2024: `unsafe {}` blocks inside `unsafe fn`, `unsafe extern` blocks, `std::env::set_var` is
  `unsafe`. Crates without FFI set `unsafe_code = "forbid"` in `[lints.rust]`.

## Lints and format

- `cargo fmt` and `cargo clippy --all-targets -- -D warnings` are gates. Silence one lint locally with
  `#[expect(clippy::x, reason = "...")]`, never a crate-wide `#![allow]`.
- No `dbg!`, `todo!()` or `unimplemented!()` left in a finished change.
