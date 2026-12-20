---
paths:
  - "**/*_test.go"
  - "**/testdata/**"
---

# Go tests

Whether tests are written follows the complexity band (`v1rus-workflow`); this is how.

- Table-driven with named cases and `t.Run`; no branching inside the table, split the test.
- Messages: `Foo(%v) = %v, want %v` (got before want); helpers call `t.Helper()`.
- `t.Context()`, `t.TempDir()`, `t.Setenv()`, `t.Cleanup()`; never `t.Fatal` from another goroutine; `t.Parallel()` only without shared state.
- stdlib `testing` + `go-cmp`; testify only if the repo already uses it.
- Hand-written fakes and real dependencies (`httptest`, a real Postgres) over generated mocks; never mock SQL.
- No `time.Sleep` for synchronisation: `testing/synctest` (1.25+) or channels.
- Integration tests behind `//go:build integration` (or the repo's convention).
- Golden files in `testdata/` with an `-update` flag; fuzz corpus in `testdata/fuzz/`.
- Benchmarks: `for b.Loop()` (1.24+) and `b.ReportAllocs()`.
- `t.Skip` names a tracked issue. Must pass `go test -race`; `-shuffle=on` exposes order dependence.
