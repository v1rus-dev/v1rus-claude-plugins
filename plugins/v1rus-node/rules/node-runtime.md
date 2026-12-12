---
paths:
  - "**/*.worker.ts"
  - "**/*.job.ts"
  - "**/*.processor.ts"
  - "**/*.repository.ts"
  - "**/*.datasource.ts"
---

# Node runtime rules

One thread serves every request. Language-level async (`AbortSignal`, floating promises, `cause`) is `v1rus-typescript:ts-async` / `ts-error-handling`.

## Event loop

- No sync CPU or I/O on a request path: `*Sync` crypto/zlib/fs, `execSync`, `JSON.parse` of megabytes. CPU-bound work goes to a worker-thread pool or a queue job.
- A regex over user input has no nested quantifiers (ReDoS).
- No `await` inside a loop over a user-sized collection and no unbounded `Promise.all`: batch the query or bound concurrency.

## Streams, cancellation, shutdown

- `pipeline` from `node:stream/promises`, never `a.pipe(b)`. Never buffer a whole upload/export; enforce size limits.
- Thread the request's `AbortSignal` to downstream calls; every outbound call has a timeout. An abort is not an `error`-level log.
- Shutdown: fail readiness and stop workers before closing the database; bound the drain below the orchestrator's grace period.
- `unhandledRejection` / `uncaughtException`: log with context and exit non-zero; never log-and-continue. `process.exit()` only in the composition root. Background intervals are `unref()`'d and cleared in `onModuleDestroy`.

## Data access

- A transaction covers the whole invariant and contains no network call, broker publish or retry loop; publish after commit or via the outbox.
- Pass the transaction client down; a repository using the root client inside a caller's transaction writes outside it.
- Pool size × replicas stays under the database's connection limit.
- No `findUnique` in a loop: one `findMany` with `in`, and `select` only returned columns.
- Prisma types and driver errors stay in `infrastructure`; map driver errors (e.g. `P2002`) to domain errors there (`node-persistence`).
