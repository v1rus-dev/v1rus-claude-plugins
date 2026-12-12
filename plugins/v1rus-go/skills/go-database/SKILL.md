---
name: go-database
description: |-
  Go database access: SQL and sqlc, pgx/pgxpool or database/sql, transactions, migrations, NULL handling, DB tests. Load when touching *.sql, sqlc config, migrations, repository code, pools or transaction boundaries. Not for choosing a new DB engine or ORM (evaluate-dependency).
---

Read [reference/database.md](reference/database.md) and `${CLAUDE_PLUGIN_ROOT}/rules/go-sql.md`. Use the repo's existing driver, query layer and migration tool. A migration that can lose data is a data-loss surface: stop and surface the policy question. With sqlc, regenerate and commit the output; if `sqlc` is missing, report it.
