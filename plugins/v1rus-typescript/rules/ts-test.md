---
paths:
  - "**/*.test.ts"
  - "**/*.test.tsx"
  - "**/*.test.mts"
  - "**/*.test.cts"
  - "**/*.test.js"
  - "**/*.test.mjs"
  - "**/*.test.cjs"
  - "**/*.spec.ts"
  - "**/*.spec.tsx"
  - "**/*.spec.mts"
  - "**/*.spec.cts"
  - "**/*.spec.js"
  - "**/*.spec.mjs"
  - "**/*.spec.cjs"
  - "test/**"
  - "tests/**"
  - "**/__tests__/**"
---

# Tests (TypeScript/JavaScript)

- The project's runner and script. New project: Vitest; `node:test` for zero-dependency libraries/CLIs; Jest only in legacy repos.
- `x.test.ts` beside `x.ts`; slower suites under `test/integration/`, `test/e2e/`. Test files are type-checked.
- Test the public contract; one behaviour per test; no real time, randomness or network.
- Mock only boundaries you do not own (network, clock, fs, randomness, third-party SDKs). Prefer
  in-memory fakes passed as parameters over module mocking; never mock your own modules. HTTP via a
  request-level interceptor, not a stubbed `fetch`. Mocks restored by runner config.
- Async tests `await` or return; rejections via `await expect(p).rejects…` / `assert.rejects`.
- No `.only`; `.skip` / `todo` only with an issue link.
- Library public types: `expectTypeOf` (Vitest typecheck) or a `// @ts-expect-error` line.
- Coverage is a ratchet on changed code, not a 100% goal. A test you break is fixed in the same change.
