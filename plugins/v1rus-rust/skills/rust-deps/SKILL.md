---
name: rust-deps
description: |-
  Rust dependency audit and crate ground truth: cargo deny/audit advisories, licenses, unused crates (cargo machete), duplicates (cargo tree -d), outdated versions, plus reading the resolved crate's real source and docs. Use for /rust-deps, a supply-chain check, or before coding against a crate API.
---

# Rust dependencies

Two jobs: **audit** the dependency tree, and establish **ground truth** for one crate before code is
written against it. Adoption verdicts for a new crate stay with `v1rus-core:evaluate-dependency`.
A tool that is not installed is reported as skipped, never installed globally without the developer's
consent; `cargo install <tool>` is a suggestion in the report.

## Audit (read-only; report, do not fix unless asked)

Run from the workspace root, in this order, recording which tools were missing:

| Check | Command | Finding |
|---|---|---|
| Advisories | `cargo deny check advisories` (with `deny.toml`), else `cargo audit` | id, crate, severity, fixed-in, the path that pulls it (`cargo tree -i <crate>`) |
| Licenses, bans, sources | `cargo deny check licenses bans sources` | only when `deny.toml` exists; otherwise recommend one |
| Unused | `cargo machete` (`cargo +nightly udeps` if the project uses it) | crate and manifest; machete has false positives for macro-only use: verify by grep |
| Duplicates | `cargo tree -d --workspace` | crates in two major versions and who pulls the old one |
| Outdated | `cargo update --dry-run --workspace` (compatible), `cargo outdated` if installed | semver-compatible bumps vs majors (a major is a plan item) |
| Lockfile | `Cargo.lock` committed, CI uses `--locked` | missing either is a finding |

Report: one table of findings by severity, then the commands that were skipped. Fixes (a targeted
`cargo update -p <crate>`, removing an unused crate, a `deny.toml` ignore with reason and date) only on
request.

## Ground truth for one crate

- Resolved version: `cargo tree -p <crate> --depth 0` or `Cargo.lock`.
- Its source (T1): `cargo metadata --format-version 1` gives the package's `manifest_path` in the
  registry cache. Read only that crate's directory, never the rest of the home directory.
- Docs for exactly that version: `https://docs.rs/<crate>/<version>/` or `cargo doc -p <crate> --no-deps`.
- Features: the crate's `[features]` and `cargo tree -e features -p <crate>`; an API that "does not
  exist" is often behind a feature.
- Latest version: `cargo search <crate> --limit 1` or `cargo info <crate>`; never from memory.
- Upgrading across a major: the crate's CHANGELOG between the two versions, surfaced in the plan.

A signature not checked against the resolved version is a hypothesis. Trust tiers: `v1rus-sources`.
