---
name: rust-pipeline-profile
description: |-
  Binds the /feature pipeline to a Rust (Cargo) project: crate-as-layer vocabulary, plan sections, which convention skill owns what, where tests live, cargo fmt/clippy/test verification. Loaded by the pipeline agents, not for general Rust questions.
---

# Pipeline profile — Rust

The pipeline agents (`planner`, `designer`, `implementer`, `test-writer`, `verifier`) and the
`finalize` skill are stack-agnostic. This profile is the **vocabulary** they use on a Rust project:
what the layers are called, what the plan must cover, where tests go, which convention skill owns which
rule.

- **Pipeline mechanics are not here.** Phase order, gates, complexity bands, artifact names, commit
  discipline and resume live in the `feature-pipeline` skill.
- **The project owns the names.** Real crate names, binaries, features and commands come from the
  project's `CLAUDE.md` and the workspace `Cargo.toml`. Never invent a crate that is not a workspace
  member, and never invent a command or an `xtask`.

## Stack identity

Markers: a root `Cargo.toml` (`[package]` or a `[workspace]` with `members`), `Cargo.lock`, `src/main.rs`
or `src/lib.rs`, often `rust-toolchain.toml`, `deny.toml`, `clippy.toml`. A Rust crate embedded in
another stack (a native module under an app) is a polyglot repo: ask which surface the task touches.

House stack for services on this profile: tokio, axum, sqlx, serde, tracing, thiserror in libraries and
anyhow in binaries. A CLI or library uses the same layering without the HTTP crate.

## Layer vocabulary

Layers are **crates in one Cargo workspace** for a service; a small tool may be one crate with the same
layers as modules (`src/domain/`, ...). Read which shape the project uses; do not split a single crate
into a workspace as part of a feature.

| Layer | Holds |
|---|---|
| `domain` crate | entities, newtypes with validation, domain errors (thiserror), port **traits** (repositories, clocks, outbound services); no tokio, sqlx, axum or serde-for-wire dependencies |
| `application` crate | use cases (one struct or function per operation) orchestrating ports, transaction boundaries, application errors |
| `infrastructure` crate | sqlx repositories and migrations, HTTP clients, message queues — implementations of the domain ports, mapping driver errors at the edge |
| `api` / bin crate | `main.rs` (the only composition root), axum router and handlers, request/response DTOs (serde), `ApiError: IntoResponse`, config loading, tracing setup, graceful shutdown |

Hard boundaries: `domain` depends on no other workspace crate; `application` depends on `domain` only;
`infrastructure` implements `domain` ports; only the bin crate wires concrete types together; wire DTOs
never leak into `domain`; no `pub` item wider than the crate needs (`pub(crate)` default).

## `architecture-plan.md` — stack sections

```
## 3. Domain changes          (types, newtypes + validation, invariants, new error variants, port traits)
## 4. Application changes     (use cases, transaction boundary, error mapping from domain)
## 5. Infrastructure changes  (sqlx queries + migration, adapters implementing ports, outbound clients
                               with timeouts)
## 6. API & wiring            (routes, handlers, DTOs, status mapping in ApiError, state/extractor
                               changes, config keys, main.rs wiring, feature flags in Cargo.toml)
```

Self-questions the plan must answer: which crate owns the code, and is a new crate actually justified;
does anything drag tokio/sqlx/axum into `domain`; does a schema change ship a migration; which errors are
new and what status each maps to; is any new work blocking or CPU-heavy inside async; are new tasks owned
and shut down; does a public API or a Cargo feature change in a breaking way; does a new crate pass
`evaluate-dependency`.

## Convention skills by area

| Area | Skill |
|---|---|
| ownership, panics, types, visibility, unsafe, lints | `v1rus-rust:rust-conventions` |
| error types, context, HTTP error mapping | `v1rus-rust:rust-error-handling` |
| tokio tasks, cancellation, blocking work, timeouts, shutdown | `v1rus-rust:rust-async` |
| tests | `v1rus-rust:rust-testing` |
| crate API ground truth, versions, advisories | `v1rus-rust:rust-dependency-intelligence` |
| `Cargo.toml`, workspace inheritance, features, lockfile | `${CLAUDE_PLUGIN_ROOT}/rules/cargo.md` (injected on edit) |
| adding or bumping a dependency | `v1rus-core:evaluate-dependency` |
| logging | `v1rus-core:v1rus-logging` (via `tracing`) |

## Request pattern

Handler (axum extractor → validated command) → use case in `application` → ports → result mapped to a
response DTO. Handlers stay thin: no SQL, no business rules. Shared state is one `AppState` (cheaply
cloneable, `Arc` inside) passed with `with_state`; no global statics for services. Validation happens
when constructing domain newtypes, so an invalid value cannot exist past the handler.

## Design-spec mapping

No UI on this stack. For an API change the "design" is the contract: routes, request/response shapes,
status codes and error bodies, written into the plan's API section; for a CLI, the command/flag surface
and its output format.

## Tests

- Unit: `#[cfg(test)] mod tests` in the same file; integration: the crate's `tests/`; HTTP: the router
  driven in-process with `tower::ServiceExt::oneshot`.
- Doubles: handwritten fakes implementing the port traits; mocking crates only if the project uses them.
- Database: `#[sqlx::test]` or a container per test binary — whatever the project already uses.
- Naming: `<behaviour>_when_<condition>`. Detail: `v1rus-rust:rust-testing`.
- Out of scope unless asked: benchmarks, fuzzing, load tests.

## Verification

In order — an earlier failure makes later results meaningless:

1. `cargo fmt --all -- --check`
2. `cargo clippy --workspace --all-targets --locked -- -D warnings` (plus the project's feature matrix,
   e.g. `--all-features`, if its `CLAUDE.md` says so)
3. `cargo test --workspace --locked` (or `cargo nextest run` + `cargo test --doc` when the project uses
   nextest); scope with `-p <crate>` during iteration, whole workspace at acceptance
4. `cargo deny check` or `cargo audit` when the project has them configured
5. sqlx offline data: when queries changed and the project uses `query!` macros with `SQLX_OFFLINE`,
   regenerate with `cargo sqlx prepare` (the project's command) and include `.sqlx/`

The full build + test run belongs to `v1rus-core:verifier`, which takes the exact commands from the
project's `CLAUDE.md` and this list. Compile check after an implementation pass: `cargo check
--workspace --all-targets`. Never read `target/`; read the console output.

## Convention skills the implementer loads

No engineer agent ships with this layer; `v1rus-core:implementer` writes all code and loads the skill
that owns the area: any Rust → `rust-conventions`; errors → `rust-error-handling`; async, tasks,
shutdown → `rust-async`; tests → `rust-testing`; calling a crate API → `rust-dependency-intelligence`.

## Finalize stack checklist

On top of the generic cleanup: `cargo fmt` clean; clippy clean without new crate-wide `allow`s; no new
`unwrap()`/`expect()` on external data; no `dbg!`/`println!`/`todo!()`/`unimplemented!()` left; every
`unsafe` has a `// SAFETY:` comment; no clone added only to satisfy the borrow checker; no blocking call
in async code; spawned tasks owned; `domain` still free of infrastructure crates; schema change has a
migration (and sqlx offline data if used); `Cargo.lock` updated only by cargo; new dependencies recorded
in the report.

## Typical expert reviews to flag

`expert-reviewer` lenses: `security` for auth, input parsing, `unsafe`, FFI, secrets in config or
`Debug` output, new dependencies; `performance` for hot paths, allocation in loops, blocking in async,
lock contention, query patterns; `architecture` for a new crate, a cross-crate move, a public API or
Cargo feature change; `product` for a changed API contract or CLI surface.
