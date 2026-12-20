---
name: rust-mvp-blueprint
description: |-
  The /mvp-init blueprint for a Rust backend service (axum + tokio + sqlx): when Rust fits the brief, cargo bootstrap, MVP workspace layout, dependencies by role, skeleton, first vertical slice, CLAUDE.md facts. Not for an existing project (rust-pipeline-profile) or a lone crate (rust-new).
---

# MVP blueprint — Rust service

The technology half of `/mvp-init` on this stack: the command owns the process, this file owns what a
Rust service *is* at hour zero. Layer vocabulary, the skill map, tests and verification discipline live
in **`rust-pipeline-profile`**; this blueprint says what to *create*.

## 1. Stack identity

Rust when the brief needs a backend service or CLI with **predictable latency, low memory, high
throughput, or strong correctness guarantees** (parsers, protocol handling, data pipelines, edge or
embedded-adjacent deployment), or the team is already a Rust team.

| Anti-signal | Go to |
|---|---|
| A CRUD API for a team with no Rust experience and a short deadline | `v1rus-node`, `v1rus-dotnet` or `v1rus-go` |
| A team that is a TypeScript team sharing types with a web client | `v1rus-node` / `v1rus-fullstack` |
| A mobile or web UI | the UI layer (`v1rus-android`, `v1rus-kmp`, `v1rus-flutter`, `v1rus-react`) |
| The service must live in an existing JVM/Kotlin codebase | `v1rus-kotlin` |

## 2. Bootstrap route

Cargo is the generator; there is no project template to download.

```
mkdir <name> && cd <name> && git init   # unless the repository already exists
# write the root Cargo.toml (virtual workspace, below) by hand, then:
cargo new --lib crates/domain
cargo new --lib crates/app
cargo new --lib crates/infra
cargo new crates/server                  # the binary
```

- Write the root `Cargo.toml` as a **virtual workspace** with `members = ["crates/*"]`, explicit
  `resolver = "3"`, and `[workspace.package]` (`edition = "2024"`, `rust-version`),
  `[workspace.dependencies]`, `[workspace.lints]`; members inherit all three (`cargo.md` rule).
- Edition 2024 needs Rust 1.85+; set `rust-version` to the toolchain the team actually builds with.
- `rust-toolchain.toml` with the stable channel and `components = ["rustfmt", "clippy"]`.
- Add dependencies with `cargo add` (it resolves the current version) after the `evaluate-dependency`
  gate; move each into `[workspace.dependencies]`.
- Commit `Cargo.lock`.

**Toolchain missing.** If `cargo` is not on PATH, do not install it and never use `sudo`. Say so in one
line, give the developer the official rustup install command for their own terminal, and continue with
everything that does not need the toolchain: the plan, the `CLAUDE.md`, file contents.

## 3. Module graph at MVP size

```
Cargo.toml                  virtual workspace
rust-toolchain.toml
crates/
  domain/                   entities, newtypes, errors, port traits
  app/                      use cases (the application layer)
  infra/                    sqlx repositories, migrations/, outbound clients
  server/                   bin: main.rs, config, telemetry, router, handlers, ApiError
docker-compose.yml          Postgres for local work
.env.example
```

Four crates from day one is cheap in Cargo and makes the dependency direction a compile error rather
than a review comment. For a CLI or a tiny service, one crate with `domain/`, `app/`, `infra/` modules
is acceptable; record the choice in `CLAUDE.md`.

| Deferred | Created when |
|---|---|
| a worker bin crate | the first background job that must survive a restart or affects API latency |
| a queue adapter | the first job that needs retries across processes |
| a cache | a measured hot read |
| OpenTelemetry export | the first downstream service; until then structured `tracing` logs |
| a shared `xtask` crate | the second repeated dev script |

## 4. Baseline dependency set, by role

Names only — **every version is resolved by `cargo add` at plan time through `evaluate-dependency`**.

| Role | Crate(s) | MVP |
|---|---|---|
| Async runtime | `tokio` (features as needed: `rt-multi-thread`, `macros`, `signal`, `time`) | mandatory |
| HTTP server | `axum`, `tower`, `tower-http` (trace, timeout, CORS, request id) | mandatory for a service |
| Serialization | `serde`, `serde_json` | mandatory |
| Database | `sqlx` (Postgres, tokio runtime, macros, migrate) | mandatory with a database |
| Errors | `thiserror` (domain, app, infra), `anyhow` (server `main`) | mandatory |
| Logging | `tracing`, `tracing-subscriber` (JSON + env filter) | mandatory |
| Config | env-based: `serde` + a small typed loader (or `figment`/`config` if the brief needs layered files) | mandatory |
| Cancellation | `tokio-util` (`CancellationToken`) | mandatory once a worker exists |
| Validation | newtype constructors; `validator` only if the project wants derive-based rules | optional |
| Auth | a JWT crate + `argon2` for passwords | with auth in the brief |
| Outbound HTTP | `reqwest` with timeouts set | when calling another service |
| OpenAPI | `utoipa` | for a client-facing API |
| Testing | `tokio` test macros, `tower` `ServiceExt`, `sqlx::test` or `testcontainers`; `proptest`/`insta` deferred | infrastructure mandatory |
| Supply chain | `cargo-deny` config (tool, not a dependency) | recommended |

## 5. Build configuration

| What | Where |
|---|---|
| Dependency versions | `[workspace.dependencies]` in the root `Cargo.toml` only |
| Edition, MSRV, license | `[workspace.package]`, inherited |
| Lints | `[workspace.lints]` (e.g. `clippy::unwrap_used = "warn"` outside tests, `unsafe_code = "forbid"` unless needed), inherited by every crate |
| Formatting | default `rustfmt`; a `rustfmt.toml` only for a real team preference |
| Migrations | `crates/infra/migrations/`, applied by `sqlx migrate run` (or `sqlx::migrate!` at startup only if the brief accepts it) |
| Compile-time checked queries | `sqlx::query!` with offline data in `.sqlx/` committed, `SQLX_OFFLINE=true` in CI |
| Container image | multi-stage Dockerfile: build with `--locked --release`, slim runtime stage as a non-root user |

## 6. App skeleton

| File | Wires |
|---|---|
| `server/src/main.rs` | load config (fail fast) → init tracing → connect `PgPool` → run migrations if configured → build `AppState` → router → `axum::serve` with graceful shutdown on SIGTERM/Ctrl-C |
| `server/src/config.rs` | a typed `Config` from env; the only place env vars are read |
| `server/src/telemetry.rs` | `tracing-subscriber` JSON in prod, pretty locally, level from `RUST_LOG` |
| `server/src/routes.rs` | the router: `/health/live`, `/health/ready` (pings the pool), `/v1/...`, `tower-http` trace + timeout + request-id layers |
| `server/src/error.rs` | `ApiError: IntoResponse`, mapping app errors to statuses with a problem-details body |
| `domain/src/lib.rs` | the slice's entity, newtypes, errors, repository trait |
| `infra/src/` | the `PgPool`-backed repository and the first migration |
| `.env.example` | every key `Config` reads, with fake values |

## 7. The first vertical slice

Real working code, no `todo!()`. **Which slice:** create-and-list of the brief's primary entity.

| Layer | Content |
|---|---|
| `domain` | `<Entity>` with a validated newtype id/name, `<Entity>Error` (not found, conflict, invalid), `trait <Entity>Repository` |
| `infra` | `Pg<Entity>Repository` with sqlx queries; unique-violation mapped to the conflict error; the migration |
| `app` | `create_<entity>` and `list_<entity>` use cases over the trait |
| `server` | `POST /v1/<entities>` and `GET /v1/<entities>` (cursor or limit/offset pagination), request/response DTOs separate from domain types |
| tests | router-level: 201 + body, 400/422 on invalid input, 409 on duplicate, list returns created item; unit on the use case with a fake repository |

The slice shows the pattern everything later copies: invalid input never reaches `domain`, responses are
DTOs, a duplicate returns the mapped 409 body (not a driver message), and every request is traced with
its request id. Whether slice tests are written follows the complexity band (`v1rus-core:v1rus-workflow`).

## 8. Project `CLAUDE.md` inputs

| Fact | Value |
|---|---|
| Layout | workspace members and what each holds; composition root `crates/server/src/main.rs` |
| Type names | `AppState`, `ApiError`, `Config`, the repository trait naming, the error enums |
| Commands | `cargo fmt --all -- --check`; `cargo clippy --workspace --all-targets --locked -- -D warnings`; `cargo test --workspace --locked` (or nextest); `cargo run -p server`; `docker compose up -d`; `sqlx migrate run`; `cargo sqlx prepare --workspace` if offline queries are used; `cargo deny check` if configured |
| Tests | unit in-module, integration in each crate's `tests/`, router tests in `server/tests/`, database strategy |
| API | base path and versioning, error body shape, pagination shape |
| Decisions | edition and MSRV, database, auth scheme, migrations at startup or as a step |
| v1rus plugins to enable | `v1rus-core`, `v1rus-rust`, `v1rus-rust-backend` (written to `.claude/settings.json` `enabledPlugins`) |

## 9. Verification

```
cargo fmt --all -- --check
cargo clippy --workspace --all-targets --locked -- -D warnings
docker compose up -d
sqlx migrate run                       # or the project's command
cargo test --workspace --locked
cargo run -p server  &  curl /health/ready and the slice endpoints
```

"Runnable" means the server starts against the Compose database, `/health/ready` is healthy, and the
slice's POST then GET round-trips. Headless: all of the above and `docker build`. Developer: anything
against real deployed infrastructure.

## 10. Who does what

`v1rus-core:implementer` builds the scaffold, loading `rust-new` (common skeleton),
`v1rus-rust-backend:rust-backend` and `v1rus-rust-backend:rust-sqlx` (service and persistence),
`rust-conventions`, `rust-error-handling`, `rust-async` and `rust-testing` by area; `v1rus-core:verifier`
runs §9. A brief for a CLI or a library uses `rust-new` with that profile instead of §3-§7.

## 11. Known first-run traps

1. **sqlx compile-time queries need a database or offline data.** `query!` fails to compile without
   `DATABASE_URL` or `.sqlx/`; run `cargo sqlx prepare` once the schema exists and commit `.sqlx/`, or
   start with the non-macro `query_as` and switch later.
2. **Feature flags missing.** tokio without `macros`/`rt-multi-thread`, sqlx without the runtime/TLS or
   `postgres` feature, axum extractors behind features: read the crate's `[features]` instead of guessing.
3. **Shutdown that never finishes or never starts.** Without `with_graceful_shutdown` and a signal
   handler, containers get SIGKILLed; with spawned tasks nobody cancels, shutdown hangs. Wire the root
   `CancellationToken` in the skeleton.
