---
paths:
  - "**/migrations/**/*.sql"
manifest: Cargo.toml
---

# SQL migrations (Rust services)

- A migration that may have run anywhere is immutable: never edit, rename or delete it; write a new one.
  sqlx checksums applied migrations and refuses to start on a changed file.
- One concern per migration; name it by intent (`<timestamp>_add_orders_status`). Create files with the
  project's tool (`sqlx migrate add -r <name>` for reversible pairs) instead of inventing a timestamp.
- Zero-downtime by default: add nullable or defaulted columns, backfill separately, then constrain;
  drop or rename in a later release after the code stopped using it. Big indexes `CONCURRENTLY`
  (Postgres; such a migration cannot run in a transaction: mark it as the tool requires).
- After a schema change, regenerate offline query data (`cargo sqlx prepare --workspace`) when the
  project commits `.sqlx/`.
