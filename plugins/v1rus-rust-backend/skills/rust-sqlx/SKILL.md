---
name: rust-sqlx
description: |-
  Persistence in a Rust service with sqlx: pool setup, compile-checked queries and offline data, repositories behind domain ports, transactions, migrations, error mapping, database tests with sqlx::test or containers. Load when writing queries, migrations or repository code in a Rust backend crate.
---

# sqlx persistence

Short rules: `${CLAUDE_PLUGIN_ROOT}/rules/rust-backend.md` § Database and
`${CLAUDE_PLUGIN_ROOT}/rules/sql-migrations.md`. A project on diesel or SeaORM keeps it; the ports,
transaction and test rules still hold. Check the sqlx version in `Cargo.lock` and its docs before using
an API (`v1rus-rust:rust-deps`).

## Pool

One `PgPool` built in `main` with `max_connections`, `acquire_timeout` and, when needed,
`after_connect`; passed in `AppState` / to repositories. Never a pool per request or a global.

## Queries

- `query!` / `query_as!` (compile-time checked) when the project has `DATABASE_URL` or committed
  `.sqlx/` (`SQLX_OFFLINE=true` in CI). After changing a query or the schema: `cargo sqlx prepare
  --workspace` (the project's command) and commit `.sqlx/`.
- Without offline data: `query_as::<_, Row>` with `bind`; never string-built SQL. Dynamic filters with
  `QueryBuilder` and `push_bind`.
- Row structs live in `infra` and map to domain types there; domain types never derive `FromRow`.

## Repositories and transactions

- A repository implements a domain port trait; methods take `&self` (pool) or an explicit executor
  (`&mut PgConnection` / `&mut Transaction`) when the use case owns the transaction.
- A transaction spans only database work; commit explicitly; dropping rolls back. Never `.await` an
  outbound HTTP call inside one.
- Map errors at the edge: `sqlx::Error::RowNotFound` → not found, a unique violation
  (`as_database_error()` + constraint name) → conflict; everything else opaque.

## Migrations

`sqlx migrate add -r <name>` (reversible) or the project's convention; applied by `sqlx migrate run` or
`sqlx::migrate!()` at startup, whichever the project documents. Zero-downtime ordering in the rule.

## Tests

- `#[sqlx::test]` gives each test a fresh database with migrations applied (needs `DATABASE_URL` to a
  server the tests may use); otherwise a container per test binary (`testcontainers`) with unique
  schemas. Never a shared developer database.
- No database available in the session: run what does not need one, report the database tests as
  skipped with the reason; never mark them passed.
