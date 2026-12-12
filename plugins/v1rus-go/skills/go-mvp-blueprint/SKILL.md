---
name: go-mvp-blueprint
description: |-
  The /mvp-init blueprint for a Go backend service, CLI or library: go mod init route, MVP package layout, baseline modules by role, run()/config/shutdown skeleton, first vertical slice, CLAUDE.md facts. Loaded by /mvp-init; also for adding a new binary to cmd/.
---

# MVP blueprint — Go

The technology half of `/mvp-init` on Go. Vocabulary, test layout and the verification order live in
`go-pipeline-profile`; this file says what to *create*. Invoke the named skill before writing that part.

## 1. Stack identity

Go when the brief asks for a **network service, worker or CLI** where a single static binary, low memory,
predictable latency and real concurrency matter, or the team already writes Go.

| Anti-signal | Go to |
|---|---|
| The team is TypeScript-only and shares types with a web client | `v1rus-node` / `v1rus-fullstack` |
| An enterprise .NET estate, EF-style domain model | `v1rus-dotnet` |
| A mobile or web UI is the product | the matching UI layer; Go only for its backend |
| Hard memory-safety or zero-GC requirements (embedded, latency-critical engines) | `v1rus-rust` |

## 2. Bootstrap route

No generator: `go mod init <module-path>` (the path from the brief or the repo host), then the file set
below. Set the `go` line explicitly to the floor the brief needs (never rely on what `init` writes).
Commit `go.mod` and `go.sum`. If `go` is not on PATH, print the install command for the developer's own
terminal and continue with what does not need the toolchain; never install it, never `sudo`.

Files: `go.mod`, `cmd/<binary>/main.go`, the `internal/` tree (§3), `Makefile` or `Taskfile.yml`,
`.golangci.yml` (v2 format), `.gitignore` (binaries), `migrations/`, `sqlc.yaml` (with a database),
`Dockerfile`, `docker-compose.yml` (local Postgres), `.env.example`.

## 3. Package layout at MVP size

Start flat; add structure only when forced (official module-layout guidance).

| Shape | Layout |
|---|---|
| Library | packages at the module root, no `cmd/` |
| Single CLI | `main.go` at the root, or `cmd/<name>/main.go` + `internal/` once logic grows |
| Service | `cmd/<service>/main.go`, `internal/<domain>/` per bounded concept, `internal/platform/` (config, logger, server, db), `migrations/` |

No `pkg/`; package by domain, not by layer. Deferred: a second binary (`cmd/<worker>`) at the first job
that must not share the API's process; `internal/<domain>/store` split at the second storage backend;
tracing at the first downstream service; a config library only when env + flags stop being enough.

**Adding a binary to an existing repo**: `cmd/<name>/main.go` with the same `main` → `run` shape (§6),
wired from existing `internal` packages; one new task-runner target; nothing else moves.

## 4. Baseline dependencies, by role

Names only; every version goes through `evaluate-dependency`. Stdlib first.

| Role | Choice | MVP |
|---|---|---|
| HTTP routing, server | stdlib `net/http` (`ServeMux` patterns) | mandatory for a service |
| Logging | stdlib `log/slog` | mandatory |
| Config | stdlib `flag` + `os.LookupEnv` | mandatory |
| Concurrency | `golang.org/x/sync/errgroup` | mandatory for a service |
| Postgres | `github.com/jackc/pgx/v5` (`pgxpool`) | with a database |
| Queries | `sqlc` (generator, as a tool) | with a database |
| Migrations | the repo's tool; greenfield picks one (goose, golang-migrate, atlas) at the gate | with a database |
| CLI framework | stdlib `flag`; cobra only for a deep subcommand tree | CLI only |
| Testing | stdlib `testing`, `github.com/google/go-cmp`, `testcontainers-go` | infrastructure mandatory; writing tests is the band's call |
| Lint / vuln | `golangci-lint`, `govulncheck` (outside the module graph or via `tool`) | mandatory in CI |

## 5. Build configuration

| What | Where |
|---|---|
| Module and go floor | `go.mod` (`go` line; `toolchain` only if CI needs it) |
| Dev tools | `tool` directives (1.24+) or CI-installed binaries |
| Commands | task runner targets `build test lint vuln fmt tidy generate run`; CI calls the same targets |
| Lint | `.golangci.yml` starting `version: "2"`, linters enabled deliberately |
| Codegen | `sqlc.yaml`, `go:generate` directives run by `generate` |
| Image | multi-stage Dockerfile, `CGO_ENABLED=0 go build -trimpath`, non-root static final stage (`go-release-build`) |

## 6. App skeleton

| File | Wires |
|---|---|
| `cmd/<svc>/main.go` | `ctx, stop := signal.NotifyContext(ctx, os.Interrupt, syscall.SIGTERM)`; `if err := run(ctx, os.Args, os.Getenv); err != nil {` print to stderr, `os.Exit(1) }` |
| `run` | parse and validate typed config (fail fast); build logger, pool (ping at startup), services, handlers; start server and workers in an `errgroup`; on cancel: readiness off, `srv.Shutdown` with a bounded timeout, then close the pool |
| `internal/platform/config` | one struct, durations as `time.Duration`, secrets only from env, a redacting `LogValue` |
| `internal/platform/httpserver` | explicit `http.Server` with `ReadHeaderTimeout`, read/write/idle timeouts, `MaxHeaderBytes`; recovery, request id, logging middleware |
| health | `/healthz` (no dependencies) and `/readyz` (pool ping, off during shutdown) |
| pprof/metrics | a separate loopback admin listener, never `DefaultServeMux` |

CLI: `run` parses flags with subcommands; exit codes 0 success, 1 error, 2 usage. Library: no `main`,
a package doc comment and one example test.

## 7. The first vertical slice

Create-and-list of the brief's primary entity, real code end to end: `migrations/0001_<entity>.sql` →
sqlc queries → store implementing the service's store interface → service with one invariant and a
not-found and a conflict error → handlers `POST` and `GET` list with a body limit, validation and the
single error → status mapping (409 on the unique violation, never the driver message). Without a
database decision: the same slice over an in-memory store behind the same interface. Tests when the
band calls for them: handler tests with `httptest` over a fake store, one integration test against
Postgres behind the `integration` tag.

## 8. Project `CLAUDE.md` inputs

Module path and `go` floor; package layout and the composition root; binaries in `cmd/`; the task
runner's command for build, fmt, vet, lint, test, integration test (tag), vuln, generate, migrate, run;
the migration tool and directory; the error type names and where the status mapping lives; integration
test prerequisites; plugins to enable: `v1rus-core`, `v1rus-go`.

## 9. Verification

`go build ./...` → `gofmt -l .` empty → `go vet ./...` → lint → `go test -race ./...` → `govulncheck ./...`
→ `go mod tidy -diff` clean → `docker build`. "Runnable": the service starts against the Compose database,
`/readyz` is healthy and the slice's `POST` then `GET` round-trips (headless, curl). A CLI runs `--help`
and one real command; a library passes its example test. Anything needing real credentials goes to the
developer.

## 10. Who does what

`v1rus-core:implementer` (or the main session) writes everything, loading `go-conventions`,
`go-http-endpoint`, `go-database` and `go-release-build` by area; `v1rus-core:verifier` runs §9.

## 11. Known first-run traps

1. **Bare `http.ListenAndServe`**: no timeouts and no graceful shutdown; every deploy drops requests.
2. **The `go` line written by `go mod init`** is the local toolchain's, silently raising the floor for CI and users.
3. **Pool created but never pinged**: `pgxpool` connects lazily, so a wrong DSN surfaces on the first request instead of at startup.
