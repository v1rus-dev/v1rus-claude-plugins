---
name: ts-testing
description: |-
  Writing TS/JS tests: runner choice, what to mock, fakes, type tests, coverage, file layout. Load when writing or refactoring tests in a TypeScript or JavaScript project; running the suite is v1rus-core:verifier, UI/e2e specifics live in the layers above.
---

# Testing

Rules: `${CLAUDE_PLUGIN_ROOT}/rules/ts-test.md` (injected on test-file edits). Whether tests are written
at all is the core `v1rus-workflow` complexity band.

- Use the project's runner and its `package.json` script; adding a runner passes `evaluate-dependency`.
- Bug fix: a failing regression test first. Retroactive tests cover the public contract.
- Run the scoped test script yourself for a quick check; a full build-and-test run is `v1rus-core:verifier`.
