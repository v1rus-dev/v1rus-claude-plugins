---
paths:
  - "**/*.ts"
  - "**/*.tsx"
  - "**/*.mts"
  - "**/*.cts"
---

# TypeScript — non-obvious rules

Only what a model omits without a reminder; idiomatic TypeScript is left to the compiler,
`typescript-eslint` and Prettier. A clearly established project convention wins.

## Types that lie

- No `any`: `unknown` and narrow. `as` asserts, it does not convert; `as unknown as T` is the same lie.
- No `!` without a reason: model the value as non-null or handle `null`.
- A type on outside data is a wish: `JSON.parse`, `res.json()`, `process.env`, storage, messages, URL
  params are parsed by a schema at the edge, once; nothing inward re-validates (`ts-boundaries-validation`).
- Type predicates and assertion functions are unchecked: prefer a schema parse; a hand-written predicate needs a test.

## Modelling

- Discriminated unions over bags of optional fields (`{ kind: 'loaded'; users } | { kind: 'failed'; error }`).
- Every `switch` over a union ends in `default: return assertNever(x)`; `default: throw` is not a guard.
- `satisfies` (not `as`, not a widening annotation) for literals that must conform and stay narrow.
- `readonly` / `as const` by default for data not meant to change; `readonly` is shallow.
- Unions of string literals or an `as const` object, not `enum`; never `const enum`.
- A type parameter used once is not a generic. Details: `ts-type-modelling`.

## Errors

- `catch (e)` is `unknown`: narrow, never `catch (e: any)` / `e as Error`.
- Wrap with `new AppError('…', { cause: err })`; never interpolate the error into the message. Subclasses set `this.name`.
- Never swallow; never log-and-rethrow at each level: add `cause`, handle once at the boundary.
- Inside `try`, `return await`, or the local `catch` never sees the rejection.
- Expected, caller-actionable failures at a boundary return a typed result; bugs and broken invariants throw (`ts-error-handling`).

## Async

- No floating promises: await, return, or detach with `.catch(report)`; bare `void p` is not a fix.
- No `forEach(async …)` or async callbacks in `() => void` slots.
- `await` in a loop is deliberate (order, rate limit) or the fan-out is concurrent and bounded.
- `Promise.race` does not cancel. Accept an `AbortSignal` parameter and pass it down every layer;
  an abort is not an error to log or render (`ts-async`).

## Modules

- `import type` / `export type` for type-only use (`verbatimModuleSyntax`).
- No deep imports into another package (`pkg/dist/internal/x`, `../../other/src`); its API is its `exports`.
- Never import through your own package's barrel; a cycle that typechecks still yields `undefined` at init.

## Escapes

`// eslint-disable-next-line <rule> -- <reason>` and `// @ts-expect-error -- <reason>`: one rule, one
line, a reason. Never `@ts-ignore`, never a file-level disable.
