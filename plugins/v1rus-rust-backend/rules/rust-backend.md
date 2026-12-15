---
paths:
  - "**/*.rs"
manifest: Cargo.toml
manifest-any:
  - '^\s*(axum|actix-web|tonic|poem|rocket|warp|salvo|sqlx|sea-orm|diesel|async-graphql)\s*[.=]'
  - '^\[.*dependencies\.(axum|actix-web|tonic|poem|rocket|warp|salvo|sqlx|sea-orm|diesel|async-graphql)\]'
---

# Rust backend rules (crates on axum, actix-web, tonic, sqlx, ...)

House stack: tokio, axum + tower-http, sqlx. A project on another framework keeps it; the rules
translate. Depth: `rust-backend`, `rust-sqlx` skills.

- **Handlers are thin**: extract → build a validated domain value → call one use case → map to a
  response DTO. No SQL, no business rules, no `reqwest` in a handler. Wire DTOs (`serde`) never enter
  `domain`.
- **One error edge**: handlers return `Result<T, ApiError>`; `ApiError: IntoResponse` maps each
  application error to a status once (not found 404, validation 400/422 with fields, conflict 409, auth
  401/403, else 500). A 500 body is generic; the chain is logged there once with
  `tracing::error!(error = ?e)`.
- **State**: one `AppState` (cheap `Clone`, `Arc` inside) via `with_state`; no global statics, no
  `lazy_static` services. Extractor order: body-consuming extractor last.
- **Config**: one typed `Config` read from env at startup (fail fast with every missing key named);
  the only place that reads env vars. Secrets never in `Debug`, logs or error bodies.
- **Database**: parameterised queries only (`query!`/`query_as!` or `bind`), never `format!` into SQL;
  every schema change is a new migration; transactions passed explicitly (`&mut Transaction`), never
  held across an outbound HTTP call; pool size and acquire timeout set.
- **Timeouts and limits**: `TimeoutLayer` (or per-route), body size limit, outbound client timeouts;
  `tower-http` trace layer with a request id on every request.
- **Shutdown**: `axum::serve(...).with_graceful_shutdown(signal)` on SIGTERM and Ctrl-C, background
  workers cancelled via a root `CancellationToken` and awaited with a deadline.
- **Health**: `/health/live` (process up) and `/health/ready` (dependencies reachable) are separate.
