---
name: node-conventions
description: |-
  NestJS and Node runtime rules a model omits: module exports, forwardRef, request scope, thin controllers, whitelisting ValidationPipe, response DTOs, shutdown hooks, event-loop blocking, transactions. Load when writing or reviewing backend code outside an edit (rules inject on edit).
---

# Node and NestJS Conventions

Two single-source rulebooks — **read them** before writing or reviewing non-trivial backend code:

- `${CLAUDE_PLUGIN_ROOT}/rules/nestjs.md` — modules, providers, controllers, pipeline, config and
  logging, `main.ts`. Injected on edits to `*.module.ts`, `*.service.ts`, `*.controller.ts`,
  `*.resolver.ts`, `*.guard.ts`, `*.interceptor.ts`, `*.filter.ts`, `*.pipe.ts`, `main.ts`.
- `${CLAUDE_PLUGIN_ROOT}/rules/node-runtime.md` — event loop, streams, cancellation, shutdown, process
  failure, data access. Injected on edits to `*.worker.ts`, `*.job.ts`, `*.processor.ts`,
  `*.repository.ts`, `*.datasource.ts`.

A review performs no edit and triggers no injection, so read them directly when reviewing. The five
most often violated:

- **`ValidationPipe` without `whitelist`** passes every undeclared field through (`{ email, isAdmin: true }`).
- **A Prisma model or entity returned from a handler** publishes every column added later.
- **No `app.enableShutdownHooks()`**: `onModuleDestroy` never runs, deploys kill in-flight work.
- **One `Scope.REQUEST` provider** makes its whole injection chain request-scoped.
- **Sync CPU work on a request path** (`scryptSync`, `readFileSync`, huge `JSON.parse`) stalls every request.

Topic skills: `nest-architecture`, `nest-di`, `nest-http-api`, `nest-error-handling`,
`node-persistence`, `node-configuration`, `node-runtime`, `node-observability`,
`node-background-jobs`, `node-testing`; TypeScript itself is `v1rus-typescript`.
