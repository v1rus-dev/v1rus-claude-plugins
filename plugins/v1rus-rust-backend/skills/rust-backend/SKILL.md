---
name: rust-backend
description: |-
  Rust service design on axum + tokio: crate layout, AppState, routing and tower layers, ApiError and problem-details, typed config, observability, graceful shutdown, Docker image. Load when building or reviewing a Rust HTTP/gRPC service crate. Persistence: rust-sqlx.
---

# Rust backend service

Rules injected on edit: `${CLAUDE_PLUGIN_ROOT}/rules/rust-backend.md`,
`${CLAUDE_PLUGIN_ROOT}/rules/rust-dockerfile.md`. A new service from zero: `v1rus-rust:rust-mvp-blueprint`
(via `/mvp-init`) or `v1rus-rust:rust-new`. Names and commands come from the project's `CLAUDE.md`.

## Crate layout

`domain` (types, errors, port traits) ← `app` (use cases) ← `infra` (sqlx repositories, clients) ←
`server` (bin: `main.rs`, config, telemetry, router, handlers, `ApiError`). The crate graph enforces
the direction; a small service may keep the same layers as modules of one crate.

## Request path

Handler (extractors → validated command) → use case → ports → DTO. Validation happens in domain
constructors, so an invalid value cannot exist past the handler. Pagination, filtering and the error
body shape are one project-wide convention, read from existing routes before adding one.

## Errors at the edge

- `ApiError` wraps application errors; `impl IntoResponse` maps each to a status and a problem-details
  body (`type`, `title`, `status`, `detail`, field errors) unless the project already has an envelope.
- Driver errors (`sqlx::Error`, `reqwest::Error`) are mapped in `infra` to the port's error; a unique
  violation becomes a conflict there, not a string match in the handler.

## Layers and middleware (tower-http)

Trace with request id (propagated to responses), timeout, body limit, CORS only with an explicit origin
list, compression if the project wants it. Auth as an extractor or a layer that yields a typed
principal; authorization checks in the use case, not only in the router.

## Config and secrets

`Config` from env (a `serde` struct, or `figment`/`config` when layered files are a requirement);
`.env.example` lists every key with fake values; secrets wrapped (`secrecy::SecretString` if the
project uses it) so `Debug` redacts them.

## Observability

`tracing-subscriber`: JSON in production, pretty locally, filter from `RUST_LOG`. Spans per request
(`#[instrument(skip_all, fields(...))]` on use cases). OpenTelemetry export only when the project has a
collector; flush it last on shutdown.

## Shutdown and background work

`main`: config → telemetry → pool → migrations (if run at startup) → state → router → `serve` with
graceful shutdown. Workers get a child `CancellationToken`, live in a `JoinSet`, and are awaited with a
deadline after the server stops accepting. Detail: `v1rus-rust:rust-async`.

## gRPC (tonic) and actix-web

Same layering: a tonic service impl is a handler (map errors to `Status` once); actix-web handlers map
via `ResponseError`. Do not mix two HTTP frameworks in one service.

## Tests

Router tests in-process: build the `Router` with fake ports, drive it with
`tower::ServiceExt::oneshot`, assert status and body. Database tests: `rust-sqlx`. Detail:
`v1rus-rust:rust-testing`.

## Image

Multi-stage, `--locked --release`, non-root, slim runtime (`rules/rust-dockerfile.md`). Verify with
`docker build` and a container start against the compose database.
