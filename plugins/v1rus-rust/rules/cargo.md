---
paths:
  - "Cargo.toml"
  - "**/Cargo.toml"
  - "Cargo.lock"
  - "**/Cargo.lock"
  - "rust-toolchain.toml"
  - "**/rust-toolchain.toml"
  - "rust-toolchain"
  - "**/rust-toolchain"
  - ".cargo/config.toml"
  - "**/.cargo/config.toml"
  - "deny.toml"
  - "**/deny.toml"
  - "clippy.toml"
  - "**/clippy.toml"
  - "rustfmt.toml"
  - "**/rustfmt.toml"
---

# Cargo Rules

- A new crate only when std or an existing dependency cannot do it; it passes `v1rus-core:evaluate-dependency` first. Resolve versions with `cargo add <crate>` / `cargo search`, never from memory.
- Removing code may orphan a dependency: check with `cargo machete` (if installed) and drop what is unused.
- Workspace: declare shared versions once in `[workspace.dependencies]` and inherit with `dep = { workspace = true }` (Cargo 1.64+); same for `[workspace.package]` (`edition`, `rust-version`, `license`) and `[workspace.lints]` + `[lints] workspace = true` (1.74+).
- Version requirements are plain caret (`"1.4"`), no `=` pins and no upper bounds; the lockfile pins.
- Features are additive: enabling one must never remove behaviour or change an API incompatibly. Turn off `default-features` deliberately and list what you need.
- `edition` and `rust-version` (MSRV) are set on every package. Edition 2024 needs Rust 1.85+; it enables the MSRV-aware resolver (`resolver = "3"`) by default. In a virtual workspace set `resolver` explicitly in `[workspace]`.
- Commit `Cargo.lock` (applications always; libraries by default per current Cargo guidance) and build CI with `--locked`.
- Never edit `Cargo.lock` by hand; use `cargo update -p <crate>` for a targeted bump.
- `[patch]` / git dependencies only with a comment saying why and when it goes; no path dependencies outside the workspace.
- Release profile tweaks (`lto`, `codegen-units`, `panic = "abort"`) are a decision recorded in the plan, not a default.
- `rust-toolchain.toml` pins the channel the team builds with, `components = ["rustfmt", "clippy"]`; do not change it as a side effect of a feature. New packages use edition 2024.
- Supply chain: `cargo deny check` (advisories, licenses, bans, sources) when `deny.toml` exists, else `cargo audit`. Never add an advisory ignore without a reason and a review date. Audit procedure: `rust-deps` skill.
