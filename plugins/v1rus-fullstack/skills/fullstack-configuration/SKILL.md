---
name: fullstack-configuration
description: |-
  Env split between a NestJS backend and a Next.js app in one repo: per-app ownership, secrets kept out of the client bundle, two API URLs, startup validation, task-runner env, dev/CI/prod matrix. Load when adding or renaming an env var or a secret may reach the browser.
---

# Environment and configuration

Almost every configuration bug here is one of three: a variable with no owner, a secret with a public
name, or a cached build made with a value that is not in the cache key. Backend config module:
`v1rus-node:node-configuration`; reading a public value in a component: `v1rus-react:web-architecture`.

## Each app owns its environment

- `apps/api/.env*`: database and cache URLs, signing keys and secrets, third-party API keys, allowed
  CORS origins, the web app's public base URL (for emails and redirects).
- `apps/web/.env*`: the API base URL as the **browser** sees it, the API base URL as the **server
  process** sees it, public feature flags, analytics id, public site URL.
- **No root `.env`**: a variable there is loaded by whichever process starts there. Repo-wide values
  (environment name, release id) are supplied by CI to both apps, and each app still declares them.
- A value both sides must agree on (a path, a header name) is code in `packages/contracts`, not two env
  vars that drift. Only values that differ per environment are env vars.

## A server secret never reaches the client

A client-exposed prefix (`NEXT_PUBLIC_` and equivalents) **inlines the value into JavaScript served to
every visitor, at build time**.

1. The prefix means "publish". Server-side frontend code reads unprefixed variables fine; a value that
   must not appear in view-source never carries the prefix.
2. The value is frozen into the artifact, so one build cannot be promoted to another environment with
   a different value. A public value that varies per environment without a rebuild is fetched at
   runtime or rendered by the server.

Enforcement:

- Server-only config lives in a module client code cannot import, made a build error by the
  framework's server-only marker (`v1rus-react:web-architecture`).
- The env schema is split: a public object (prefixed variables only) and a server object; no path
  from a client component to the server one.
- A secret is never read at module scope in a file anything client-side reaches — bundlers include
  what is reachable, not what runs.
- Review: a new prefixed variable is a deliberate publication.

**Two API URLs.** The browser uses the public, routable URL (a public variable). The frontend's own
server process may use an internal address (service name, private host) — not public. One variable
for both either leaks the internal address into the bundle or routes server traffic out through the
public internet.

## Validate at startup

Each app parses its environment **once, at startup, against a schema**, and refuses to start on
failure, naming the variable.

- The parsed, typed object is the only way the app reads config; no `process.env` elsewhere.
- Coerce in the schema: port is a number, URL is a URL, enum is an enum; `"false"` is a truthy string.
- The frontend also validates in its build configuration step, so a missing variable fails the build.
- Never print the parsed config or log a secret value, including in a parse error message
  (`v1rus-core:v1rus-logging`).

Adding a variable is a **four-place change**: the app's schema, its `.env.example`, the task's `env`
in `turbo.json` (else the cache serves a build made with another value), the environment's secret
store.

## Dev / CI / prod

| | Local | CI | Production |
|---|---|---|---|
| Secrets | `.env.local` per app, from `.env.example`, never committed | CI secret store, per job | platform secret manager; never in an image or the repo |
| Infrastructure | `docker-compose` | the same compose file, ephemeral | managed services |
| API URLs | localhost, or one origin behind the dev proxy if production is one origin | compose service names | real public and internal hostnames |
| Public values | `.env.local` | job config | set at **build** time |
| Missing variable | app refuses to start | job fails at boot | deploy fails before serving traffic |

Local development mirrors production's **topology** (same origin arrangement, same cookie attributes
except `Secure`).

Related: `monorepo-layout`, `fullstack-auth`, `fullstack-verification`.
