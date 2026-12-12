---
name: go-pipeline-profile
description: |-
  Feature-pipeline stack profile for Go services, CLIs and libraries: package layout vocabulary, plan sections, which convention skill owns what, test placement, command discovery and the ordered verification set. Loaded by the pipeline agents on a go.mod project.
---

# Pipeline profile — Go

The pipeline agents (`planner`, `designer`, `implementer`, `test-writer`, `verifier`) and the
`finalize` skill are stack-agnostic. This profile is the **vocabulary** they use on a Go project.

- **Pipeline mechanics are not here.** Phase order, gates, complexity bands, artifacts and commits live
  in the `feature-pipeline` skill.
- **The project owns the names.** Module path, packages, binaries and commands come from the project's
  `CLAUDE.md`, `go.mod` and its task runner. Never invent a package path or a command.

No engineer agent ships with this layer: `v1rus-core:implementer` writes the code, loading the skills below.

## Stack identity

Markers: `go.mod` (and `go.sum`) at the root or per module; `go.work` for a multi-module workspace;
`cmd/<binary>/main.go` for services and CLIs; `.golangci.yml`, `Makefile`/`Taskfile.yml`, `sqlc.yaml`.
Shape: a **service** (`cmd/` + `internal/`, an HTTP or gRPC server), a **CLI** (`cmd/<name>` or `main.go` at
the root) or a **library** (packages at the module root, no `main`). With several `go.mod` files, find the
module that owns the changed files first.

**Command discovery** (Phase 0, when `CLAUDE.md` does not list them), in priority order:
`CLAUDE.md`/README, `Makefile`/`Taskfile.yml` targets, CI workflow files (CI is the authority on flags:
tags, race, shuffle). Also read: `go version`, `go env GOTOOLCHAIN GOFLAGS GOWORK`, and the `go`,
`toolchain`, `tool` and `replace` lines of `go.mod`; lint config and its `version:`; codegen
(`go:generate`, `sqlc.yaml`); integration build tags and whether a container runtime is present. Tool
resolution per step: project command → `go tool <name>` (a `tool` directive) → PATH → report
`TOOL MISSING: <name>`. Never install anything with elevated privileges. Record the command table in
the plan (and suggest adding it to `CLAUDE.md`).

## Layer vocabulary

Layers are **packages**, packaged by domain, not by technical layer.

| Layer | Holds |
|---|---|
| `cmd/<binary>` | thin `main`: root context from `signal.NotifyContext`, calls `run(ctx, args, env) error`; config parsing and wiring (the composition root) |
| `internal/<domain>` | domain types, the service with business rules, the store **interface** it consumes, domain errors |
| `internal/<domain>/<transport>` or `internal/httpapi` | handlers, request/response types, error → status mapping, middleware |
| `internal/<domain>/store` or `internal/postgres` | store implementations, sqlc output, transactions |
| `internal/platform` (or the repo's name) | shared infrastructure: logger setup, HTTP server, DB pool, config |
| library root packages | the public API of a library module; helpers stay unexported or in `internal/` |
| `migrations/`, `api/`, `deploy/` | non-Go assets |

Hard boundaries: domain packages never import transport or status codes; `internal/` is never imported
from another module; no `pkg/` in new code; no package cycles (the compiler enforces it); interfaces
live with the consumer.

## `architecture-plan.md` — stack sections

```
## 3. Domain changes        (types and invariants, new domain errors, service methods, the store
                             interface the service needs)
## 4. Storage changes       (SQL + sqlc queries, migration (forward-only), store implementation,
                             transaction boundary)
## 5. Transport changes     (routes and methods, request/response types, validation, status mapping,
                             middleware, whether the API change is breaking)
## 6. Wiring and build      (constructors called from run(), config keys and defaults, new
                             binaries in cmd/, go.mod changes, Makefile/Taskfile targets)
```

Self-questions: does the change raise the `go` line or add a module (both are plan decisions); who owns
and stops every new goroutine; does every blocking path take `ctx`; where does the transaction start and
end; is a migration backward-compatible with the running version; does an exported API change break
callers of a library.

## Convention skills by area

| Area | Skill |
|---|---|
| language rules, review checklist, concurrency | `v1rus-go:go-conventions` |
| handlers, routing, server, shutdown, HTTP clients | `v1rus-go:go-http-endpoint` |
| SQL, sqlc, pgx, transactions, migrations | `v1rus-go:go-database` |
| error types, wrapping, slog | `v1rus-go:go-errors-and-logging` |
| tests | `v1rus-go:go-testing` |
| Dockerfile, task runner, ldflags, lint config | `v1rus-go:go-release-build` |
| go-line bump, `go fix` | `v1rus-go:go-modernize` |
| performance work | `v1rus-go:go-perf` |
| adding or bumping a module or tool | `v1rus-core:evaluate-dependency` + the `go-mod` rule |

## Request pattern

Handler: decode (body limited, validated) → call the service with `ctx` → map the error once → encode.
Service: business rules, owns the transaction via the store. Store: queries only, no business rules.
A CLI command follows the same split: flag parsing in `cmd/`, behaviour in an `internal` package.

## Design-spec mapping (designer)

Backend only: the design phase is normally skipped. When an API is the product surface, the designer's
output is the API contract (routes, payloads, error shapes, status codes), matching the repo's existing
API conventions or its OpenAPI file.

## Tests

- Location: `_test.go` beside the code; `package foo` for white-box, `package foo_test` for API-surface tests.
- Framework: stdlib `testing` + `go-cmp`; testify only where the repo already uses it.
- Doubles: hand-written fakes; `httptest` for HTTP; a real database (testcontainers or a CI service) for storage, never SQL mocks.
- Integration tests behind the repo's build tag (`integration` by default) — run only when a container runtime is present; otherwise reported as not run.
- Detail: `v1rus-go:go-testing`.

## Verification

The full run belongs to `v1rus-core:verifier` with the commands discovered above. Order (an earlier
failure makes later results meaningless):

1. Build: `go build ./...`.
2. Format: `gofmt -l .` prints nothing (or the project's formatter).
3. Static analysis: `go vet ./...`, then the project lint (`golangci-lint run` or its target); a missing lint config is reported, never added silently.
4. Tests (when the band calls for them): `go test -race -shuffle=on` on the affected packages, the whole module before a PR; `-count=1` against a hiding cache; integration via the tag.
5. When `go.mod`/`go.sum` changed or before a release: `govulncheck ./...`.
6. Hygiene when relevant: `go generate ./...`, `sqlc generate`, `go mod tidy -diff`, then `git diff --exit-code` on generated files; on a go-line bump `go fix -diff ./...`.

No-logic edits (comments, renames, imports) need build and vet only. `go test -json` when output must be
parsed. Report missing tools as `TOOL MISSING`, never as a pass. Never read the module cache or build cache.

## Convention skills the implementer loads

`v1rus-core:implementer` loads the skill that owns the area: any Go code → `go-conventions`; handlers and
servers → `go-http-endpoint`; storage → `go-database`; errors and logs → `go-errors-and-logging`; build
files → `go-release-build`. It reads an external module's API for the version in `go.mod` with `go doc`,
never from memory, and does not edit `go.sum` or the `go` line.

## Finalize stack checklist

On top of the generic cleanup: `gofmt`-clean; no `fmt.Println`/`log.Print` debugging left; every new
goroutine owned and stopped; `defer cancel()` after every derived context; no error both logged and
returned; no committed local `replace` or `go.work`; `go mod tidy` leaves no diff; generated code
regenerated, not hand-edited; new exported identifiers documented; `http.Server` timeouts set on any new
server; migrations forward-only.

## Typical expert reviews to flag

`expert-reviewer` lenses: `security` for auth, input handling, outbound requests to user-supplied URLs,
secrets and SQL; `performance` for hot paths, new fan-out, pool sizing or allocation-heavy loops;
`architecture` for new packages or binaries, exported library API changes, a go-line bump or a new
dependency; `product` when an API change is visible to clients.
