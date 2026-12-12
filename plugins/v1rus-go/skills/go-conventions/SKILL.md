---
name: go-conventions
description: |-
  v1rus Go conventions and the Go review checklist: errors, context, goroutine ownership, API shape, SQL and HTTP safety. Load when writing or reviewing Go outside an edit (the rules are injected on edit), or when a diff adds goroutines, channels or locks.
---

# Go conventions

The rulebook is `${CLAUDE_PLUGIN_ROOT}/rules/go-core.md` and `${CLAUDE_PLUGIN_ROOT}/rules/go-concurrency.md`,
injected automatically before any `.go` edit. **Read them** when reviewing: a review performs no edit and
triggers no injection. By area: `go-test.md`, `go-sql.md`, `go-mod.md`, `go-build.md` in the same directory.
The `go` line in `go.mod` decides which language features are valid.

The most-violated items:

- An error is handled once: returned with context **or** logged, never both; `errors.Is/As`, never `err.Error()` matching.
- `ctx` is the first parameter of anything that blocks, is never stored, and every `WithCancel`/`WithTimeout` has `defer cancel()`.
- Every goroutine has an owner, a stop signal and a waiter; fan-out is bounded.
- `main` is thin and calls `run(ctx, args) error`; no side-effecting `init()`.

## Review checklist (for `v1rus-core:reviewer` and self-review)

Report real problems only; style stays silent unless it breaks an explicit repo convention. In priority order:

1. **Correctness**: nil/zero values, `defer` in loops, shadowed `err`, loop-variable capture (a bug only below go 1.22).
2. **Errors**: swallowed or double-handled, lost `%w`, panics crossing APIs, unchecked `Close` on writes.
3. **Context**: not propagated, stored, missing `cancel`, blocking calls that ignore `ctx.Done()`.
4. **Concurrency**: walk [reference/concurrency-checklist.md](reference/concurrency-checklist.md) for every new goroutine; require `go test -race` on the affected packages and a test that proves each worker stops.
5. **Data**: string-built SQL, transaction scope and rollback, destructive or non-backward-compatible migrations, NULL handling (`go-database`).
6. **Network/security**: `http.Server` without timeouts, `http.DefaultClient`/`DefaultServeMux`, unbounded bodies, secrets in logs or errors, `math/rand` for secrets, path or command injection (`go-http-endpoint`).
7. **Compatibility**: exported API changes, a `go`-line or dependency change the plan does not have.

Read-only commands that confirm a finding: `go build ./...`, `go vet ./...`, `go doc <pkg>`.
