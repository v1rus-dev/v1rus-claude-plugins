---
name: monorepo-layout
description: |-
  Fullstack TypeScript monorepo shape (pnpm workspaces + Turborepo): apps vs packages, allowed dependencies, when to extract a shared package, task graph and cache correctness. Load when adding an app or package, placing shared code, or debugging Turborepo tasks.
---

# Monorepo layout

One repository, two deployables, one install. The point of the arrangement: a contract change is
**one commit both sides typecheck against**. Everything below protects that.

File-level rules for `package.json`, `turbo.json`, `tsconfig.base.json`, `.env.example` and
`docker-compose*.yml` are in `${CLAUDE_PLUGIN_ROOT}/rules/workspace.md`, injected on edit. Read it
directly when reviewing. Inside one app: `v1rus-node:nest-architecture`,
`v1rus-react:web-architecture`; inside one publishable package: `v1rus-typescript:ts-package-structure`.

## Layout

```
apps/
  api/            NestJS service          — v1rus-node owns its insides
  web/            Next.js app             — v1rus-react owns its insides
packages/
  contracts/      API contract: schemas, inferred types, route descriptors  (leaf)
  config/         shared tsconfig / lint / formatter / test presets         (leaf)
  ui/             shared React components — only once a second consumer exists
e2e/              Playwright suite driving the real api + web
turbo.json  pnpm-workspace.yaml  tsconfig.base.json
docker-compose.yml   local + CI infrastructure, not the apps
```

`apps/*` are deployables (entry point, environment, runtime). `packages/*` are libraries: no env
reading, no side effects at import, no server start. pnpm + Turborepo is the default; the project's
`CLAUDE.md` may name an equivalent — the rules are about the graph, not the tool.

## Dependency rules

```
apps/api ──▶ packages/contracts ◀── apps/web
   └──▶ packages/config ◀─────────────┘        e2e ──▶ packages/contracts
```

- **An app never imports another app** — not a type, not a constant. What both need moves into a
  package; if it cannot (server-only or React-only), it was a missing contract, not shared code.
- A package never imports an app. No cycles between packages.
- **`packages/contracts` is a leaf**: it is loaded into the browser bundle and the server alike, so no
  Nest, React, Node built-ins or ORM types.
- Prefer two packages with a clear direction to one package with `server/` and `client/` folders: only
  the package boundary is enforced.
- Every cross-package import is a `workspace:*` entry in the importing package's own `package.json`.

## When a shared package is created

| Situation | Where it goes |
|---|---|
| A shape crosses the wire | `packages/contracts`, from the first endpoint |
| A preset both apps use | `packages/config` |
| A pure function both apps need | `packages/contracts` if it is contract semantics, else `packages/core` — at the **second** consumer |
| A component used by two front-ends | `packages/ui`, when the second front-end exists |
| Needed by one app only | stays in that app |

Adding one: a directory covered by `pnpm-workspace.yaml` globs (`e2e/` included), `"private": true`,
the standard script verbs, a `tsconfig.json` extending the base, a single public entry point
(consumers never deep-import `src`), declared `workspace:*` in consumers, outputs declared in
`turbo.json`, install from the root.

## Task graph

A task must be correct **when it is skipped**, which is most of the time.

- `typecheck` is a first-class task, not a side effect of `build`; it runs even when an app's build is
  cached, because it catches a contract change on both sides at once.
- `lint` and `typecheck` do not depend on `build` unless they consume generated artifacts, so CI runs
  them in parallel with it.
- Affected filtering (`--filter=...[<base ref>]`) makes a one-app PR run one app's tasks; a change to
  `packages/contracts` marks both apps affected automatically — the blast radius CI should see.
- `outputs`, `env`, `^build`, persistent and uncached tasks: `rules/workspace.md`.

## One toolchain

TypeScript, linter, formatter, test runner and package manager exist **once** for the workspace
(catalog entries referenced by every package). Two TypeScript versions produce errors that reproduce
in one package only. Versions are resolved through `evaluate-dependency`; flag choices are
`v1rus-typescript:ts-project-config` and `ts-lint-and-format`.

Related: `api-contract`, `fullstack-configuration`, `fullstack-verification`.
