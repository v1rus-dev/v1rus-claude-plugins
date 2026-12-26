---
name: fullstack-pipeline-profile
description: |-
  Binds the /feature pipeline to a TypeScript monorepo holding a NestJS backend and a Next.js web app: seam vocabulary, contract-first plan sections and order of work, workspace-wide verification. Loaded by the pipeline agents; one-app repos use node- or web-pipeline-profile.
---

# Pipeline profile — TypeScript fullstack (NestJS + Next.js)

The pipeline agents (`planner`, `designer`, `implementer`, `test-writer`, `verifier`) and the
`finalize` skill are stack-agnostic. This profile is the **vocabulary of the seam**: the workspace
layout, what the plan settles before either half is written, the order of work, and how the whole
repository is verified.

- **Pipeline mechanics are not here** (phase order, gates, complexity bands, artifacts, commits):
  they are the `feature-pipeline` skill's.
- **Each half's vocabulary is not here either.** This profile composes: backend detail is
  `v1rus-node:node-pipeline-profile`, frontend detail is `v1rus-react:web-pipeline-profile`. Load this
  one first, then the one for the half being worked on.
- **The project owns the names.** App, script and task names come from the repository's `CLAUDE.md`,
  its `package.json` files and `turbo.json`. Never guess a command.

## Stack identity

One repository with **both** a NestJS app and a Next.js app: a workspace manifest at the root
(`pnpm-workspace.yaml` or `workspaces`), one lockfile, `turbo.json` (or an equivalent task runner),
`apps/*` holding both apps, and a shared package both import. Backend only → node profile; frontend
only against an API owned elsewhere → web profile. A task confined to one app may use that app's
profile; anything crossing the seam uses this one.

## Layer vocabulary

| Location | Holds |
|---|---|
| `apps/api/` | the NestJS service — internals per `v1rus-node:node-pipeline-profile` |
| `apps/web/` | the Next.js app — internals per `v1rus-react:web-pipeline-profile` |
| `packages/contracts/` | payload schemas, inferred types, route descriptors, the shared error body. A leaf: no framework, no ORM types, no `process.env` |
| `packages/config/` | shared tsconfig, lint, formatter and test presets |
| `packages/ui/` | shared components, only once a second consumer exists |
| `e2e/` | Playwright suite driving both apps against real infrastructure |
| root | workspace manifest, one lockfile, task pipeline, `tsconfig.base.json`, `docker-compose` |

Hard boundaries: an app never imports another app; a package never imports an app;
`packages/contracts` depends on nothing in the workspace; each app owns its environment, no root
`.env`. Detail: `monorepo-layout` and `${CLAUDE_PLUGIN_ROOT}/rules/workspace.md`.

## `architecture-plan.md` — stack sections

Ordered **contract first**: sections 3 and 4 are what make the halves implementable independently.

```
## 3. Contract changes   (schemas added/changed in packages/contracts, route descriptors, error
                         codes, request vs response shapes; breaking or not, and the
                         additive-then-subtractive sequence when it is)
## 4. Seam decisions     (auth: does the route need a session, read on server or client;
                         config: which new env var belongs to which app, public or secret;
                         caching and revalidation across the seam)
## 5. Backend half       (per node-pipeline-profile's sections)
## 6. Frontend half      (per web-pipeline-profile's sections)
## 7. Verification plan  (contract tests, whether an e2e is warranted, seed data)
```

Self-questions the plan must answer:

- Is every wire shape declared **once**, in `packages/contracts`? A type on both sides or an `as` onto
  a response is a plan finding.
- If the contract change is breaking, does the sequence keep the workspace typechecking after
  **every** commit?
- Do the halves ship together or can one deploy first? That decides whether a single-step contract
  change is legal (`api-contract`).
- Does anything new read the session — in middleware, a server component or the browser — and does
  the server-side path forward the credential explicitly?
- Is every new env var in the right app, its schema, its `.env.example` and the task's `env` list,
  and does the frontend now need a value that is only safe on the server?

## Convention skills by area

| Area | Skill |
|---|---|
| workspace layout, package boundaries, task pipeline | `monorepo-layout` |
| the shared contract, breaking changes, DTO ownership | `api-contract` |
| session across the seam, cookies, refresh, logout | `fullstack-auth` |
| env split, public versus secret, startup validation | `fullstack-configuration` |
| contract tests, e2e, seeding, CI order | `fullstack-verification` |
| inside the backend | `v1rus-node:*`, starting from `node-pipeline-profile` |
| inside the frontend | `v1rus-react:*`, starting from `web-pipeline-profile` |
| typing, validation, async, errors | `v1rus-typescript:*` |

## Presentation pattern

Owned by the halves: `v1rus-node:nest-architecture` for the backend, `v1rus-react:web-architecture`
and `v1rus-react:react-state-management` for the frontend. The seam fixes one thing: the frontend
never re-declares a backend shape, and a response is **parsed** with the contract schema, never
asserted into a type.

## Design-spec mapping (designer)

As in the frontend layer (`v1rus-react:web-ui-conventions`, `v1rus-react:web-styling`). A field the
mockup shows and the API does not return is a contract change in plan section 3, not a frontend
workaround.

## Tests

| What | Where | With |
|---|---|---|
| Backend unit / integration | `apps/api` | per `v1rus-node:node-testing` |
| Frontend unit / component | `apps/web` | per `v1rus-react:web-testing` |
| **Contract tests** | `apps/api`, real handler, test database | response and error schemas from `packages/contracts` |
| **e2e** | `e2e/` | Playwright against both apps, real database, storage-state login |

Never re-test through the browser a business rule a backend integration test covers. Seeding and
reset: `fullstack-verification`.

## Verification

`v1rus-core:verifier` runs the whole list, from the repository root, through the task runner, with
commands from the project's `CLAUDE.md`. Stop at the first failure — every later result would be
misleading:

1. Install with the frozen lockfile.
2. `typecheck` over the **whole workspace**, not the changed app: it is the only gate that sees a
   contract break on the side nobody edited.
3. `lint` on the affected set.
4. `build` on the affected set, dependencies first.
5. `docker compose up` for the test infrastructure, then migrate and seed, when tests need the
   database.
6. Tests on the affected set, contract tests included (a change to `packages/contracts` marks both
   apps affected).
7. e2e when both halves or the seam changed.

Never read `node_modules/`, `.turbo/`, `.next/` or `dist/`; read the console output.

## Order of work

No engineer agent ships on this stack; `v1rus-core:implementer` implements, one dispatch per half,
in a fixed order:

1. **Contract** — `packages/contracts` changes alone and the workspace typechecks (the frontend's new
   errors are the change becoming visible, not a break).
2. **Backend half** — `apps/api` against the contract, with its contract tests. Workspace files and
   `docker-compose` go with the half they serve, backend by default.
3. **Frontend half** — `apps/web` and `e2e/` against the same contract; it waits for the contract,
   not for a backend deployment.

Halves 2 and 3 may run in parallel only once step 1 is committed and both dispatches state the
contract is frozen. A half that needs a contract change stops; the contract changes once, centrally.
Never two dispatches editing `packages/contracts`, a workspace file or the same `.env.example`.

**Done with one half finished** is a milestone, not a feature: report "backend half implemented and
contract-tested; frontend half outstanding" and leave the task open. Shippable alone only when the
plan says so up front: a contract-only commit, or a backend half behind a contract nothing consumes
yet. Never a frontend wired to an endpoint that does not exist; a green run proves nothing about a
half that has no tests.

## Convention skills the implementer loads

Contract step: `api-contract`, `v1rus-typescript:ts-boundaries-validation`. Backend half: this
profile's seam skills it touches plus `v1rus-node:node-pipeline-profile`'s list. Frontend half: the
same plus `v1rus-react:web-pipeline-profile`'s list. Workspace files: `monorepo-layout`; env vars:
`fullstack-configuration`; session: `fullstack-auth`.

## Finalize stack checklist

- No shape declared twice; no `as` or `any` over a response.
- `packages/contracts` still a leaf: no framework, ORM, Node built-in or `process.env` import.
- No app imports another app; every new cross-package import is declared `workspace:*` in the
  importing package.
- Every new env var is in its app's schema, its `.env.example` and the task's `env`; no secret gained a
  client-exposed prefix.
- New tasks declare `outputs` and `env`; nothing persistent is a `dependsOn` target.
- Session: server-side calls forward the credential, no cookie set during a render, single-flight
  refresh, logout clears server session, both cookies and client caches.
- Where the complexity band calls for tests, a contract test exists for every endpoint of critical behaviour the frontend
  consumes, error body included.
- Workspace-wide typecheck and lint are clean from the root.

## Typical expert reviews to flag

`security` is mandatory for auth, cookies, CORS, the public/secret split or a new client-exposed
variable; `architecture` for a new package, a changed boundary or a revisited contract mechanism;
`performance` for a new server-rendered data path, an N+1 behind a new endpoint or a grown payload;
`product` for a new screen or navigation change.
