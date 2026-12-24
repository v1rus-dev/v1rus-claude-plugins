# v1rus-rust-backend

Profile layer for Rust services. Depends on `v1rus-rust` (and through it `v1rus-core`).

```
claude plugin install v1rus-rust-backend@v1rus-dev
```

Applies **per crate**: its rules fire only in crates whose own `Cargo.toml` depends on `axum`,
`actix-web`, `tonic`, `poem`, `rocket`, `warp`, `salvo`, `sqlx`, `sea-orm`, `diesel` or `async-graphql`
(the marker list is `PROFILES["backend"]` in `v1rus-rust/hooks/cargo-hooks.py`). A CLI or library
crate in the same workspace keeps the core rules.

| Component | Covers |
|---|---|
| `rules/rust-backend.md` | Thin handlers, one `ApiError`, `AppState`, typed config, parameterised SQL, timeouts, graceful shutdown, health |
| `rules/sql-migrations.md` | Immutable migrations, zero-downtime ordering, offline query data |
| `rules/rust-dockerfile.md` | Multi-stage, cached dependencies, `--locked`, non-root, `STOPSIGNAL` |
| `skills/rust-backend` | Service layout, request path, errors at the edge, tower layers, config, observability, shutdown, tests, image |
| `skills/rust-sqlx` | Pool, checked queries and `.sqlx/`, repositories, transactions, migrations, database tests |

The MVP blueprint for a new service stays in `v1rus-rust` (`rust-mvp-blueprint`), because `/mvp-init`
routes to it by stack; it names this layer for the generated `enabledPlugins`.

No agents, no commands: see `v1rus-rust`.
