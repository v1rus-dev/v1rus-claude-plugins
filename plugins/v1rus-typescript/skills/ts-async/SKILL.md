---
name: ts-async
description: |-
  Async TypeScript traps: floating promises, async callbacks in void slots, awaits in loops and bounded concurrency, all/allSettled/any/race semantics, AbortSignal propagation, cleanup, stale responses, single-flight caching. Load when writing concurrent code, fetch wrappers, cancellation or timeouts.
---

# Async

## Floating promises

Every promise is awaited, returned, or detached with a handler. An unhandled rejection terminates a
modern Node process by default.

```ts
saveDraft(doc);                         // floating
void saveDraft(doc).catch(reportError); // deliberately detached
```

Bare `void saveDraft(doc)` only silences the lint. Detection needs type-aware
`no-floating-promises` (`ts-lint-and-format`).

## Async callbacks in void slots

`items.forEach(async (i) => { await save(i); })` neither waits nor handles rejections; the same holds
for event listeners, timers and any `() => void` callback (`no-misused-promises`). Use `for … of` with
`await` (sequential) or `await Promise.all(items.map(save))` (concurrent).

## `await` in a loop

Sequential is right when iterations depend on each other, order or a rate limit matters, or memory
forbids holding all results — say so if not obvious. Otherwise it is an accidental N× latency.
For unbounded input bound the concurrency (worker loop over a shared iterator, chunks, or the
project's limiter; a new one is `evaluate-dependency`).

## Combinators

| | Semantics and the catch |
|---|---|
| `Promise.all` | rejects on first failure; the others **keep running** |
| `Promise.allSettled` | never rejects; inspect the failures, do not filter them away |
| `Promise.any` | first fulfilment; `AggregateError` if all fail |
| `Promise.race` | first settlement; the loser keeps running — a timeout report, not a cancel |

## `AbortSignal`

- Accept `{ signal }` as a parameter and pass it to every call below; never replace the caller's signal.
- Compose: `AbortSignal.timeout(ms)`, `AbortSignal.any([caller, local])`.
- Cancellation is cooperative: `signal.throwIfAborted()` between steps of long work.
- An abort is not a failure (`ts-error-handling`).
- `addEventListener(…, { signal })` unsubscribes a whole group on abort.

## Cleanup

Release in `finally`, abort path included. `await using` + `Symbol.asyncDispose` (TypeScript 5.2+,
runtime support or polyfill needed) for scope-bound resources. Clear timers on every exit path.

## Traps

- `new Promise(async (resolve, reject) => …)`: a throw inside hangs the promise forever.
- A constructor cannot await: use a static async factory.
- Stale responses: overlapping requests resolve out of order — abort the previous one or drop
  responses whose request tag is no longer current.
- Single-flight caches store the **promise**, and delete the entry on rejection.
