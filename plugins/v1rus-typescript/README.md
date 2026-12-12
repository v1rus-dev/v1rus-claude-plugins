# v1rus-typescript

The TypeScript language and toolchain layer shared by every v1rus TypeScript project, backend and
web alike. Depends on `v1rus-core`; base for `v1rus-node`, `v1rus-react` and `v1rus-fullstack`.

```
/plugin install v1rus-typescript@v1rus-dev     # v1rus-core is installed automatically
```

Nothing here knows what a component, a controller or a route is.

## What it contains

| Component | Content |
|---|---|
| [`rules/typescript.md`](rules/typescript.md) | The compact rulebook (types that lie, unions and the `never` guard, errors with `cause`, floating promises and `AbortSignal`, type-only and deep imports, escapes with a reason). Injected before any `.ts` / `.tsx` / `.mts` / `.cts` edit. |
| [`rules/ts-package.md`](rules/ts-package.md) | `package.json`, `.npmrc`, `pnpm-workspace.yaml` conventions. |
| [`rules/ts-test.md`](rules/ts-test.md) | Test-file conventions (runner, mocks, layout). |
| `skills/typescript-conventions` | Front door to the rulebook for reviews and planning. |
| `skills/ts-project-config` | Options beyond `strict`, module resolution, ESM, build vs `tsc --noEmit`, declarations, aliases. |
| `skills/ts-type-modelling` | Discriminated unions, exhaustiveness, `satisfies`, branded ids, unions over enums, generics, utility-type traps. |
| `skills/ts-boundaries-validation` | Parse at every I/O boundary, schema-derived types, env config, where not to validate. |
| `skills/ts-error-handling` | `unknown` in `catch`, error classes with `code` and `cause`, Result vs throw. |
| `skills/ts-async` | Floating promises, combinators, `AbortSignal`, cleanup, stale responses. |
| `skills/ts-package-structure` | `exports` maps, deep imports, aliases, barrels, cycles, workspace packages. |
| `skills/ts-lint-and-format` | Flat config, type-aware rules, v1rus additions, Prettier, disable discipline. |
| `skills/ts-testing` | Writing tests; running them is `v1rus-core:verifier`. |
| `skills/ts-supply-chain` | npm/pnpm mechanics, hardening, publishing (the adopt decision is `evaluate-dependency`). |
| `skills/ts-security-checklist` | JS/TS-specific sinks for the `expert-reviewer` security lens. |
| `skills/ts-perf-profile` | Measuring CPU, memory, event loop, startup and `tsc` time. |
| `skills/ts-checkjs` | Type-checking plain JavaScript with JSDoc. |

## Design notes

- **One source per rule.** The rulebook lives once in `rules/`; the `path-rules` hook injects it
  before a matching edit, and `typescript-conventions` points at it for contexts that never edit.
- **No agents and no pipeline profile.** "TypeScript" is not a stack a project is laid out in; the
  profiles live in `v1rus-node`, `v1rus-react` and `v1rus-fullstack`, and the pipeline runs on the
  `v1rus-core` workers (`implementer`, `verifier`, `reviewer`).
- **Not here:** React/JSX/Next (`v1rus-react`), NestJS/Prisma/Node runtime (`v1rus-node`), monorepo
  tooling and cross-app contracts (`v1rus-fullstack`).
- **`hooks/path-rules.py`** is a byte-identical copy of core's: each layer installs on its own.
- **No pinned versions.** The version numbers that appear are minimum language versions for a
  mechanism (`isolatedDeclarations`, `await using`); package versions come from `evaluate-dependency`.
