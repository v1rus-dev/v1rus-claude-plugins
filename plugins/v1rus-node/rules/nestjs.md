---
paths:
  - "**/*.module.ts"
  - "**/*.service.ts"
  - "**/*.controller.ts"
  - "**/*.resolver.ts"
  - "**/*.guard.ts"
  - "**/*.interceptor.ts"
  - "**/*.filter.ts"
  - "**/*.pipe.ts"
  - "**/main.ts"
---

# NestJS rules

Only what a model omits without a reminder. TypeScript itself (types, ESM, async, lint) is `v1rus-typescript`'s.

## Modules and providers

- `exports` is the module's public API; export only what another module uses. A feature module never imports another feature's internals: go through a port, a shared module or an event.
- `forwardRef` marks a missing third module: extract the shared contract or invert one edge with an event. Keep it only with a comment saying why.
- Module config arrives via `register`/`registerAsync`, never `process.env` inside the module.
- Constructor injection only (`private readonly`). Swappable dependencies (repository, clock, outbound client) are injected by a token declared next to the interface in `domain`.
- Singleton scope by default. `Scope.REQUEST` makes the whole injection chain request-scoped up to the controller; use an `AsyncLocalStorage` request context instead.
- Async init in `onModuleInit`, never the constructor. Anything holding a resource releases it in `onModuleDestroy`.

## Controllers

- A controller maps HTTP to one application call and back: no business rules, no ORM, no transactions.
- Input is a DTO class with validation decorators; the global `ValidationPipe` runs with `whitelist`, `forbidNonWhitelisted` and `transform`. No `enableImplicitConversion`: convert per field (`@Type` + `@IsInt`, `ParseIntPipe`, `ParseUUIDPipe`).
- Output is an explicit response DTO. Never return a Prisma model, entity or domain object; `@Exclude` on a type you do not own is not a safeguard.
- `@Res()` disables interceptors and the serializer; use `@Res({ passthrough: true })` to set a header or cookie.
- Errors leave as thrown typed domain errors; one exception filter owns the wire format (`nest-error-handling`).

## Pipeline

- Order: middleware → guard → interceptor → pipe → handler → interceptor → filter. Authorisation is a guard, not handler code; a guard never writes.
- An interceptor never swallows an error. A filter never sends a stack, an internal message or driver text to the client.

## Config and logging

- `process.env` is read only in the config module, validated at startup (`node-configuration`).
- No `console.*`: the injected structured logger with the correlation id. Never log tokens, auth headers, passwords, full bodies or PII.

## main.ts

- Registers the global validation pipe, exception filter, serializer, URI versioning, CORS allowlist and security headers, and `app.enableShutdownHooks()` (without it `onModuleDestroy` never runs on SIGTERM).
- Wiring only: no business logic, no environment branching the config object already answers.
