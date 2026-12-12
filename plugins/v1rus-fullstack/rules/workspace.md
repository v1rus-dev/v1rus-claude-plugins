---
paths:
  - "**/package.json"
  - "**/turbo.json"
  - "**/tsconfig.base.json"
  - "**/.env.example"
  - "**/docker-compose*.yml"
  - "**/docker-compose*.yaml"
---

# Fullstack workspace files

Only what breaks quietly across apps; general `package.json` and package-manager rules are in
`v1rus-typescript`'s `ts-package.md`. Shape and reasoning: the `monorepo-layout` skill.

## `package.json`

- A package declares every module it imports in its **own** `package.json`; resolving through the
  root or hoisting works locally and fails in a one-app Docker build.
- Same script verbs in every package (`build`, `dev`, `lint`, `typecheck`, `test`): the task runner
  addresses them by name.
- `packageManager` only in the root. A lockfile inside `apps/*` or `packages/*`: delete it, reinstall
  from the root.
- `packages/contracts` depends on nothing in the workspace and on no framework, ORM or Node built-in.
  No app depends on another app.

## `turbo.json`

- Every task declares `outputs`; without them the cache hits and the build directory stays empty.
- Every env var a task reads is in its `env` (or `globalEnv`); an undeclared one is not in the cache
  key and a build made with another value is served as current.
- `build` and `test` depend on `^build`. `typecheck` is its own task and runs workspace-wide.
- `dev` and watchers: `persistent: true`, `cache: false`, never a `dependsOn` target. `e2e` and tests
  that need a database or a running server: `cache: false`.

## `tsconfig.base.json`

- The one compiler baseline; packages `extends` it and override only `jsx`, `lib`, `outDir`, `types`
  and similar package-specific options. Loosen a flag in the one package that needs it, with a
  comment, never in the base.
- No path alias into another package's `src`: depend on the package and import its entry point.

## `.env.example` (per app)

- No root `.env`: each app owns its variables. Real `.env*` files are never committed.
- Lists every variable the app reads, one line each, marked secret or public.
- A secret never gets a client-exposed prefix (`NEXT_PUBLIC_` and equivalents inline the value into
  the browser bundle at build time). The browser API URL and the server-process API URL are two
  variables.
- A new variable lands in four places in one change: the app's env schema, this file, the task's
  `env` in `turbo.json`, the environment's secret store (`fullstack-configuration`).

## `docker-compose*.yml`

- Local and CI infrastructure only (database, cache, mail catcher), not the apps; CI uses the same
  file.
- Explicit image tag (never `latest`), explicit ports, named volumes, throwaway credentials.
