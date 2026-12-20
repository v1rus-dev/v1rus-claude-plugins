---
name: rust-lib-api
description: |-
  Public API and release discipline for a Rust library: semver rules, cargo-semver-checks, feature design, docs and doc tests, MSRV, re-exports, sealed traits. Load when changing a library crate's pub items, features or version, or before publishing.
---

# Rust library API

The short rules are `${CLAUDE_PLUGIN_ROOT}/rules/rust-lib.md` (injected on edit of a publishable lib
crate). This skill is the procedure around them.

## Before changing a `pub` item

- List the item's users inside the workspace (`ast-index` or grep) and decide: additive (minor),
  breaking (major) or internal (`pub(crate)`). A breaking change in a minor release is a bug.
- Prefer additive paths: a new function or builder method over a changed signature; a
  `#[deprecated(since, note)]` alias for one release over a rename.

## Semver check

- `cargo semver-checks check-release -p <crate>` against the last published version (or
  `--baseline-rev <tag>` for an unpublished crate) when the project uses it or the crate is published.
  Not installed: say so and do the manual list from `rules/rust-lib.md`.
- The version bump in `Cargo.toml` matches the verdict; the CHANGELOG entry names every breaking item.

## Features

- Additive only; `default` minimal; optional dependencies behind `dep:` features.
- Check combinations the project supports: at least `--no-default-features` and `--all-features`
  (`cargo hack --feature-powerset` if the project uses it).
- Document each feature in the crate docs (`#![cfg_attr(docsrs, feature(doc_cfg))]` if the project
  already does).

## Docs

- `cargo doc --no-deps` without warnings (`RUSTDOCFLAGS="-D warnings"` if CI does it); `#![warn(missing_docs)]`
  on published crates.
- Doc examples are tests: `cargo test --doc` (nextest does not run them). Hidden setup lines with `#`.

## MSRV

`rust-version` is a promise: do not use newer language or std features than it allows; raising it is a
decision recorded in the plan and the CHANGELOG.
