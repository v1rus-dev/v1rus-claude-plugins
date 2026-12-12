---
name: ts-error-handling
description: |-
  TypeScript error handling: unknown in catch, Error subclasses with name, code and cause, instanceof pitfalls, never swallow or log-and-rethrow, return await in try, aborts that are not failures, Result vs throw. Load when writing a catch block, an error type or deciding throw vs typed result.
---

# Errors

## `catch` binds `unknown`

Anything can be thrown (string, `undefined`, `DOMException`, a bare object). Narrow; never
`catch (e: any)` or `e as Error`. One normalizer at the outermost boundary, not casts at call sites:

```ts
export function toError(value: unknown): Error {
  return value instanceof Error ? value : new Error(String(value), { cause: value });
}
```

## Error types

```ts
export class AppError extends Error {
  readonly code: ErrorCode;                     // literal union
  constructor(message: string, options: { code: ErrorCode; cause?: unknown }) {
    super(message, { cause: options.cause });
    this.name = new.target.name;                // else every subclass logs as "Error"
    this.code = options.code;
  }
}
```

- Pass the original as `cause`; interpolating it into the message loses stack, type and fields.
  Check that the project's logger walks the `cause` chain.
- Discriminate on `code`, not `instanceof` alone: `instanceof` fails across duplicate package copies,
  realms (worker, iframe, vm) and some transpile targets.
- Messages are for engineers: no user copy, personal data or tokens. User text derives from `code` at the UI.

## Rules that get broken

- Never swallow (`catch {}`, `catch { return null }`); a truly ignorable error gets a one-line comment why.
- Do not log-and-rethrow at every layer: add `cause`, handle once where a decision is possible.
- `return await` inside `try`, or the local `catch` never runs.
- `finally` never returns or throws (it discards the pending result or error).
- An abort (`AbortError`) is control flow: not logged, reported or shown as an error (`ts-async`).
- `Promise.all` keeps only the first error; use `AggregateError` / `allSettled` when several failed.
- An assertion function needs an explicit `asserts` return annotation, not an inferred arrow `const`.

## Result versus throw

| Situation | Shape |
|---|---|
| Expected, enumerable failure the caller decides on at a boundary (not found, unauthorized, rejected input, offline) | typed result |
| Unrecoverable at any depth (retries exhausted, corrupt state) | throw |
| Programmer error, broken invariant, impossible variant | throw, always |
| Partial failure over many items | per-item results |

```ts
export type Result<T, E> = { ok: true; value: T } | { ok: false; error: E };
```

Consume with an exhaustive `switch`. A Result library is an `evaluate-dependency` decision. Keep
results at boundaries (inside a module, throw) — otherwise every signature carries one and
`.unwrap()` becomes `!` with more letters. "Not found" is an answer, not an exception.

Exactly one place per entry point (request handler, job runner, UI error boundary, process handler)
turns an escaped error into a response, a log and a report; its framework shape belongs to the layer above.
