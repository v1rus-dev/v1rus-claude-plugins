# v1rus-go

Go layer of the v1rus marketplace for services, CLIs and libraries. Depends on `v1rus-core`. No charter and
no agents: the core pipeline (`implementer`, `test-writer`, `verifier`, `reviewer`) does the work, and this
layer gives it the Go vocabulary through `go-pipeline-profile` and the skills below.

## Contents

Rules (injected by `hooks/path-rules.py` on writes to matching files): `go-core` and `go-concurrency`
(`**/*.go`), `go-mod` (`go.mod`, `go.sum`, `go.work`; includes the Go mechanics of the dependency gate),
`go-test` (`*_test.go`, `testdata/`), `go-sql` (`*.sql`, sqlc config, `migrations/`), `go-build`
(Dockerfile, Makefile, Taskfile, golangci/goreleaser config).

Skills:
- `go-pipeline-profile`: binds `/feature` and `/bugfix` to a Go project; command discovery and the ordered
  verification set used by `v1rus-core:verifier`.
- `go-mvp-blueprint`: `/mvp-init` blueprint for a Go service, CLI or library; also adding a binary to `cmd/`.
- `go-conventions`: door to the rules plus the Go review checklist (concurrency checklist in `reference/`).
- `go-http-endpoint`, `go-database`, `go-errors-and-logging`, `go-testing`, `go-release-build`,
  `go-modernize`, `go-perf`: knowledge skills with bodies in `reference/`.

Dependencies go through `v1rus-core:evaluate-dependency`; the Go-specific commands (`go list -m`,
`go doc <pkg>@<version>`, `govulncheck`, `go mod tidy`) are in the `go-mod` rule.

## Verification of facts

Language and stdlib gates quoted in rules and skills (1.22 loop vars and `ServeMux` patterns, 1.24
`t.Context`/`B.Loop`/`tool` directive, 1.25 `WaitGroup.Go`/`testing/synctest`/`CrossOriginProtection`, 1.26
`errors.AsType`/`slog.NewMultiHandler`/`T.ArtifactDir`, 1.27 `encoding/json/v2`) were checked against the
Go distribution's `api/go1.*.txt`. Not verified (tools absent locally): golangci-lint config details,
govulncheck binary mode, sqlc, benchstat, pgx helper names, testcontainers API, goreleaser. Skills say so
where it matters.

## Assumptions

Format: choice, why, how to reverse.

1. No `pkg/`; `cmd/` + `internal/` only (official layout guide). Existing repos keep theirs. Reverse: `go-mvp-blueprint` §3.
2. Stdlib `ServeMux` first, no router framework. Reverse: `skills/go-http-endpoint/reference/http.md`.
3. `pgx` + `pgxpool` as the default Postgres driver; sqlc for CRUD; no ORM unless chosen. Reverse: `skills/go-database/reference/database.md`.
4. `log/slog` only for new code. Reverse: `rules/go-core.md`.
5. Fakes over generated mocks; stdlib `testing` + `go-cmp` over testify unless the repo uses it. Reverse: `rules/go-test.md`.
6. `gofumpt` not mandated. Reverse: `rules/go-build.md` and the profile's Verification.
7. Small dev tools via the `tool` directive; heavy linters outside the module graph (advisory). Reverse: `rules/go-mod.md`.
8. Migration tool chosen per repo; greenfield picks one at the dependency gate. Reverse: name one in `rules/go-sql.md`.
9. Integration tests behind the `integration` build tag unless the repo has another convention. Reverse: `rules/go-test.md`.
10. `go fix` modernization is its own change. Reverse: `skills/go-modernize/SKILL.md`.
11. CLI framework left to the repo (stdlib `flag` default, cobra for deep trees); exit codes 0/1/2. Reverse: `go-mvp-blueprint` §6.

## Install

```
/plugin marketplace add v1rus-dev/v1rus-claude-plugins
/plugin install v1rus-go@v1rus-dev
```
