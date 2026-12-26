---
name: rust-pipeline-profile
description: |-
  Feature-pipeline stack profile for a Rust (Cargo) project: per-crate profiles (backend, cli, lib, android, embedded), crate-as-layer vocabulary, plan sections, which skill owns what, tests, ordered cargo verification. Loaded by the pipeline agents, not for general Rust questions.
---

# Pipeline profile: Rust

The pipeline agents (`planner`, `designer`, `implementer`, `test-writer`, `verifier`) and the `finalize`
skill are stack-agnostic. This profile is the **vocabulary** they use on a Rust project.

- **Pipeline mechanics are not here**: phase order, gates, bands, artifacts and commits live in
  `feature-pipeline`.
- **The project owns the names**: crates, binaries, features, targets and commands come from its
  `CLAUDE.md` and `Cargo.toml` files. Never invent a crate that is not a workspace member, a command
  or an `xtask`.

No engineer agent ships with the Rust layers: `v1rus-core:implementer` writes the code, loading the
skills below.

## Stack identity and crate profiles

Markers: `Cargo.toml` (`[package]` or `[workspace]`), `Cargo.lock`, `rust-toolchain.toml`, `deny.toml`.
A Rust crate inside another stack (an Android app with a `rust/` directory) is polyglot: the Android
half follows its own profile, the bridge follows `v1rus-rust-android`.

**Profiles are per crate**, decided by the crate's own `Cargo.toml`; one workspace can mix them. The
SessionStart report of `v1rus-rust` lists every package with its profile; otherwise read the manifests.

| Profile | Marker in the crate's manifest | Layer with its rules and skills |
|---|---|---|
| backend | `axum`, `actix-web`, `tonic`, `sqlx`, `sea-orm`, `diesel` ... | `v1rus-rust-backend` |
| android | `uniffi`, `jni`, `ndk`, `android_logger` | `v1rus-rust-android` (also pulls `v1rus-android`) |
| embedded | `esp-hal`, `embassy-*`, `cortex-m(-rt)`, `defmt`, `embedded-hal` | `v1rus-rust-embedded` (replaces std rules) |
| cli | `clap`, `argh`, `lexopt` | this layer: `rules/rust-cli.md` |
| lib | `src/lib.rs`, publishable | this layer: `rust-lib-api` |
| desktop (`tauri`), wasm (`wasm-bindgen`) | | no v1rus layer: core rules only, say so in the plan |

A crate needing a layer that is not installed: record it in the plan's assumptions and tell the
developer the install command; continue with the core rules.

## Layer vocabulary

Layers are **crates of one workspace** (or modules of one crate for a small tool; never split a crate
into a workspace as part of a feature). Generic shape; a profile layer refines it for its crates:

| Layer | Holds |
|---|---|
| `domain` | types, validated newtypes, domain errors (`thiserror`), port traits; no runtime, I/O or wire crates |
| `app` / use cases | operations orchestrating ports, transaction boundaries, application errors |
| adapters (`infra`, `ffi`, `hal`) | implementations of ports: database, HTTP clients, FFI surface, hardware drivers |
| entry (`bin`, `server`, `cli`, firmware `main`) | the only composition root: config, wiring, startup, shutdown |

Hard boundaries: `domain` depends on no workspace crate; dependency direction is the crate graph;
only the entry crate wires concrete types; `pub(crate)` by default.

## `architecture-plan.md`: stack sections

```
## 3. Crates and profiles   (touched crates, their profile, a new crate and why, Cargo features)
## 4. Domain changes        (types, newtypes, invariants, errors, port traits)
## 5. Adapter changes       (per profile: queries + migration / FFI surface / drivers; timeouts)
## 6. Entry & wiring        (routes or CLI surface or exported API; config; main wiring; Cargo.toml)
```

Self-questions: which crate owns the code and is a new crate justified; does anything pull a runtime
or wire crate into `domain`; which errors are new and how each surfaces at the edge; is any new work
blocking inside async; are new tasks owned and shut down; does a `pub` item, a Cargo feature or the
MSRV change incompatibly; does a new crate pass `evaluate-dependency`.

## Convention skills by area

| Area | Skill |
|---|---|
| ownership, panics, unsafe, types, lints; the review checklist | `v1rus-rust:rust-conventions` |
| error types, context, where errors are mapped | `v1rus-rust:rust-error-handling` |
| tokio tasks, cancellation, blocking work, shutdown | `v1rus-rust:rust-async` |
| tests | `v1rus-rust:rust-testing` |
| crate API ground truth, dependency audit | `v1rus-rust:rust-deps` |
| public API, semver, features, docs | `v1rus-rust:rust-lib-api` |
| a new crate or project | `v1rus-rust:rust-new` |
| HTTP, persistence, config, deployment | `v1rus-rust-backend:rust-backend`, `v1rus-rust-backend:rust-sqlx` |
| uniffi / JNI bridge, cargo-ndk, Kotlin side | `v1rus-rust-android:rust-android` |
| no_std, embassy, esp-hal, flashing | `v1rus-rust-embedded:rust-embedded` |
| adding or bumping a dependency | `v1rus-core:evaluate-dependency` |

Name the applicable ones in the plan; the profile-layer skills apply only when that layer is installed.

## Presentation and design-spec mapping

No UI on this stack. The "design" is the contract written into the plan: routes, payloads and status
codes (backend); commands, flags, output format and exit codes (cli); the exported API and its errors
(lib, android). A Tauri or Android UI is designed in its own stack.

## Tests

- Unit: `#[cfg(test)] mod tests` in the same file; integration: the crate's `tests/`; doc tests for
  public API examples. Doubles: handwritten fakes behind port traits; a mocking crate only if the
  project uses one. Detail: `rust-testing`.
- Embedded: hardware-independent logic tested on the host in a `std`-capable crate; on-target tests
  only if the project has them (`rust-embedded`).
- Naming: `<behaviour>_when_<condition>`. Out of scope unless asked: benchmarks, fuzzing, load tests.

## Verification

In order; an earlier failure makes the later ones meaningless. While iterating only `cargo check -p <crate>`; which tests run
when is *When tests run* in `v1rus-core:v1rus-workflow`; feature matrix and targets from the project's `CLAUDE.md`.

1. `cargo fmt --all -- --check`
2. `cargo clippy --workspace --all-targets --locked -- -D warnings` (embedded crates: their target,
   without `--all-targets`)
3. `cargo nextest run --workspace --locked` plus `cargo test --doc` when the project uses nextest, else
   `cargo test --workspace --locked`
4. `cargo deny check` / `cargo audit` when configured
5. Profile extras: sqlx offline data (`cargo sqlx prepare`), regenerated uniffi bindings, firmware
   `cargo build --release` for the target

`v1rus-core:verifier` runs the full set. While coding run `cargo check -p <crate>` after a coherent piece
of work, not after every edit. The `v1rus-rust` hook runs clippy + tests on changed crates once, before the
session stops; it does not replace acceptance and is off in a mission. In `mission.json` a step's `build` is
`cargo check -p <crate> --all-targets` (or `cargo clippy` with the same scope), without tests; `suite` is 1–3 over the workspace; `slow` holds ignored, device, load and
other long tests. A step's `tests` names a filter: `cargo nextest run -p <crate> <name>`. Never read `target/`.

## Finalize stack checklist

The `rust-conventions` review checklist, plus: `cargo fmt` clean; no new crate-wide `allow`; `Cargo.lock`
changed only by cargo; new dependencies listed in the report; profile-layer items (migration with
schema change, regenerated bindings, firmware size) when those crates changed.

## Typical expert reviews

`security`: auth, input parsing, `unsafe`, FFI, secrets in config or `Debug`, new dependencies.
`performance`: hot paths, allocation in loops, blocking in async, lock contention, queries, firmware
size and power. `architecture`: a new crate, a cross-crate move, a public API or feature change.
`product`: a changed API contract or CLI surface.
