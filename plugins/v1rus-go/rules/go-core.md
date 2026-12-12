---
paths:
  - "**/*.go"
---

# Go code conventions

Only what a model omits without a reminder; gofmt, vet and the project's linter enforce the rest. (advisory) = judgment call. Existing code keeps its style (minimal diff); repos that already use `pkg/` or testify keep them.

## Language level
- Check the `go` line in `go.mod` before using a newer feature: per-iteration loop vars and `range` over int 1.22+, iterators 1.23+, `testing.B.Loop` and `t.Context()` 1.24+, `sync.WaitGroup.Go` and `testing/synctest` 1.25+, `errors.AsType` and `new(expr)` 1.26+. Never raise the `go` line as a side effect.
- `any`, not `interface{}`; `slices`, `maps`, `cmp`, `strings.Cut*` over hand-written helpers.

## Packages and API
- Package names short, lowercase, singular; no `util`/`common`/`helper`; no stutter (`orders.Service`); no `Get` prefix; initialisms keep case (`userID`).
- Doc comment on every exported identifier, starting with its name; state concurrency safety and cleanup duties (`Close`).
- No side-effecting `init()`, no mutable package state; dependencies through constructors. `os.Exit`/`log.Fatal` only in a thin `main` that calls `run(ctx, args) error`.
- Accept interfaces, return concrete types; small interfaces live in the consumer, added when a second implementation exists, not "for mocking" (advisory).
- Never pointer-to-interface; always comma-ok type assertions; don't mix receiver kinds on one type.
- `nil` slice over `[]T{}` unless JSON needs `[]`; copy slices/maps that cross an API boundary and are retained.
- No naked `bool` parameters; config struct over functional options unless most callers pass none; never `ctx` in options. `time.Duration`/`time.Time` in APIs, never raw ints.

## Errors
- Handle once: return with context OR log, never both.
- `fmt.Errorf("load config %q: %w", path, err)`: lowercase, no "failed to", `%w` last. `%v` where the cause must stay opaque (API/storage boundary).
- `errors.Is`/`As`/`AsType`; never `==` on wrapped errors or matching `err.Error()`.
- Sentinel `ErrFoo` for a branchable condition, typed `FooError` when callers need data, else plain wrap; export only what callers match.
- No `panic` for expected failures; never across a public API. No `_` discard without a comment; check `Close` on written files.
- Map errors to HTTP/gRPC status once, at the transport edge.

## Context
- `ctx context.Context` first parameter of anything doing I/O or blocking; never stored in a struct, never nil; `context.Background()` only in `main`, init and tests.
- `defer cancel()` right after `WithCancel`/`WithTimeout`. `ctx.Value` only for request-scoped data with an unexported key type.
- Outbound calls carry ctx (`NewRequestWithContext`, `QueryContext`).

## Security and logging
- `log/slog` with attrs and `*Context` variants; libraries take a `*slog.Logger`. No second logging library.
- Never log secrets, tokens, DSNs, bodies or config structs; secret-bearing types implement a redacting `slog.LogValuer`.
- `crypto/rand` for secrets. Never build SQL, shell commands or HTML by string formatting.
