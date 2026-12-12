---
name: go-testing
description: |-
  How Go tests are written: table-driven tests, fakes, httptest, synctest, golden files, fuzzing, benchmarks, testcontainers integration tests behind a build tag. Load when writing, fixing or reviewing *_test.go or a flaky Go test. Whether to write tests is the complexity band's call.
---

# Go testing

The rules are `${CLAUDE_PLUGIN_ROOT}/rules/go-test.md` (injected on a `_test.go` edit); recipes for
`synctest`, testcontainers, fuzzing, benchmarks, golden files and test flags are in
[reference/testing.md](reference/testing.md).

- Match the repo's assertion library and integration-test gating; never add a test framework as part of a feature.
- Fakes are hand-written, in-memory, beside the test or in an `<pkg>test` package; storage is tested against a real database.
- A bug fix starts with a failing regression test.
- Run: `go test -race` on the affected packages (`-count=1` when the cache may hide flakiness); integration tests only with their tag and a container runtime. The full run belongs to `v1rus-core:verifier` with the commands from `go-pipeline-profile`.
