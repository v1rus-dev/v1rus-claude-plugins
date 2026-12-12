---
name: rust-dependency-intelligence
description: |-
  Ground truth for a Rust crate: the resolved version's real source in the cargo registry, docs.rs for that version, latest version via cargo, advisories via cargo audit or cargo deny, cargo tree for duplicates and features. Load before coding against a crate API or choosing/upgrading a crate.
---

# Rust Dependency Intelligence

Training data goes stale and existing call sites show only the slice of an API the project uses. Before
writing code against a crate or changing its version, establish ground truth. Trust tiers: the
`v1rus-sources` skill; the adoption verdict: `v1rus-core:evaluate-dependency`.

## Reading the real API of the resolved version

- Find the resolved version: `cargo tree -p <crate> --depth 0` (or `Cargo.lock`).
- Read its source (T1 ground truth) under the cargo registry source cache:
  `$CARGO_HOME/registry/src/<index>/<crate>-<version>/` (`CARGO_HOME` defaults to `~/.cargo`). Read only
  that crate's directory — never browse the rest of the home directory. `cargo metadata
  --format-version 1` gives each package's `manifest_path` if the path is unclear.
- Generated docs for exactly that version: `https://docs.rs/<crate>/<version>/` or
  `cargo doc -p <crate> --no-deps` locally.
- Feature flags: the crate's `Cargo.toml` `[features]` and `cargo tree -e features -p <crate>`; an API
  that "does not exist" is often behind a feature.

## Versions, advisories, health

| Question | How |
|---|---|
| Latest version | `cargo search <crate> --limit 1`, `cargo info <crate>` if available, or crates.io; never from memory |
| Outdated deps | `cargo update --dry-run` (compatible), `cargo outdated` if installed |
| Known advisories (RustSec) | `cargo audit`, or `cargo deny check advisories` when the project has `deny.toml` |
| License / banned / duplicate crates | `cargo deny check`; `cargo tree -d` for duplicates |
| What breaks on upgrade | the crate's CHANGELOG / GitHub releases between the two versions; a major bump is a plan item |
| Maintained at all | crates.io recent downloads and last release, repository activity, archived flag |

If a tool is not installed, say so and fall back to crates.io and the repository; do not install tools
globally without the developer's consent.

## When to use which

- Coding against a crate already in the build → registry source + docs.rs for the same version.
- Bumping → latest version + advisories + changelog diff, surfaced in the plan before `Cargo.toml` changes.
- New crate → `evaluate-dependency`, which drives this plus a verdict.

A signature not verified against the resolved version is a hypothesis, never a fact.
