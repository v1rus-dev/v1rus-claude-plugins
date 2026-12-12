---
name: ts-project-config
description: |-
  tsconfig and the type gate: options beyond strict, moduleResolution and specifiers, ESM, verbatimModuleSyntax, tsc --noEmit vs bundler builds, references, declarations, path aliases. Load when editing tsconfig or typecheck/build scripts, or debugging import resolution; not ESLint.
---

# TypeScript Project Configuration

## `strict` is the floor

`"strict": true` is assumed. Not included in it, and each closing a real bug class:

| Option | Catches |
|---|---|
| `noUncheckedIndexedAccess` | `arr[0]` / `record[key]` become `T \| undefined` — the highest-value non-default |
| `exactOptionalPropertyTypes` | `{ name: undefined }` no longer satisfies `{ name?: string }` |
| `noImplicitOverride` | a method that stopped overriding after a base rename |
| `noFallthroughCasesInSwitch`, `noImplicitReturns` | fallthrough, a branch that forgets to return |
| `noUnusedLocals`, `noUnusedParameters` | refactor leftovers |
| `noPropertyAccessFromIndexSignature` | makes a guessed key (`obj['k']`) visibly different from a declared one |

- Enable them at project creation; retrofitting `noUncheckedIndexedAccess` is a migration.
- **Never loosen the config to silence an error**: fix the code or use a one-line `@ts-expect-error -- reason`.
- `skipLibCheck: true` stays on; `allowJs` only during an active migration.

## Modules and resolution

- **`bundler`** for code a bundler consumes: extensionless relative imports, `module: "preserve"` or `esnext`, `noEmit`.
- **`node16` / `nodenext`** for code the runtime loads: relative imports carry the emitted extension
  (`./thing.js` from `thing.ts`). TypeScript never rewrites specifiers.
- **`node` / `node10`** never in new code: it ignores `exports` maps.
- ESM (`"type": "module"`) is the default: no `__dirname` (use `import.meta.url` / `import.meta.dirname`),
  no `require` (dynamic `import()` is async), JSON imports need an import attribute, CJS interop
  goes through the default export and often disagrees with the types.

## Type-only imports

`verbatimModuleSyntax: true`: type-position imports are `import type`, enforced; otherwise the
compiler keeps type-only imports (runtime deps, cycles) or drops side-effect imports.
`isolatedModules: true` whenever the build is not `tsc` (esbuild, swc, Babel); it also bans `const enum`.

## Build is not typecheck

- esbuild, swc, Vite and Babel strip types unchecked: a green build proves nothing.
- `typecheck` is its own script (`tsc --noEmit`, or `tsc -b` with references) and a required CI step.
- Watch for a second tsconfig used by the build that diverges from the checked one.
- `incremental: true`; multi-package repos use `composite` + `references` and `tsc -b`.

## Declaration output

- Consumed packages: `declaration` + `declarationMap` (go-to-definition lands in source); `composite` for referenced projects.
- `isolatedDeclarations` (TypeScript 5.5+) makes emit per-file and parallel at the cost of explicit
  return types on exports: take it for a published library, skip it for an app.
- The emitted declarations are a public contract (`v1rus-code-policies`).

## Path aliases

`paths` is compile-time only; the runtime needs its own resolver (package `imports` or a bundler alias),
or the build typechecks and the process cannot start. Preference order: `ts-package-structure`.

TypeScript and tool versions come from `evaluate-dependency`; a TypeScript major is a migration.
