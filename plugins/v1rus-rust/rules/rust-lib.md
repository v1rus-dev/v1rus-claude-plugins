---
paths:
  - "**/*.rs"
manifest: Cargo.toml
manifest-files:
  - src/lib.rs
manifest-none:
  - '^publish\s*=\s*false'
  - '^crate-type\s*=\s*\[[^\]]*"(cdylib|staticlib)"'
---

# Rust library API rules (publishable library crates)

Applies to a crate with `src/lib.rs` that is not `publish = false`: its `pub` items are a semver contract.

- Nothing leaks: no dependency's type in a public signature unless that dependency is re-exported
  deliberately (it is then part of your semver). No `anyhow`, `Box<dyn Error>` or `pub` fields that
  freeze the layout.
- `#[non_exhaustive]` on public enums and structs that may grow; constructors or builders instead of
  public fields.
- Every `pub` item has a `///` doc; fallible functions have `# Errors`, panicking ones `# Panics`,
  `unsafe fn` has `# Safety`. Examples in docs are doc tests and must compile.
- Breaking change = major bump: removing/renaming a `pub` item, changing a signature, adding a variant
  to an exhaustive enum, a new required trait method, tightening bounds, raising MSRV (by project
  policy). Check with `cargo semver-checks` when the project uses it (`rust-lib-api` skill).
- Cargo features are additive and documented; code compiles with `--no-default-features` and with
  `--all-features`; no feature changes behaviour of an existing API.
- Traits callers should not implement are sealed.
