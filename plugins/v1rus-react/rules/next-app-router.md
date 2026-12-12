---
paths:
  - "**/app/**/page.tsx"
  - "**/app/page.tsx"
  - "**/app/**/layout.tsx"
  - "**/app/layout.tsx"
  - "**/app/**/route.ts"
  - "**/app/route.ts"
  - "**/app/**/loading.tsx"
  - "**/app/loading.tsx"
  - "**/app/**/error.tsx"
  - "**/app/error.tsx"
  - "**/app/**/not-found.tsx"
  - "**/app/not-found.tsx"
  - "**/app/**/template.tsx"
  - "**/app/template.tsx"
  - "**/middleware.ts"
---

# Next.js App Router rules

React rules are in `react.md`. The App Router changes across majors (async `params`/`searchParams`,
`fetch` and route-handler caching defaults, `use cache`): check the behaviour for the Next version the
project resolves before writing a route file (`v1rus-core:v1rus-sources`).

## Server/client boundary

- `"use client"` marks a boundary: the module and everything it imports ship to the browser. Never put
  it on a page or layout to make one control interactive; push it to the smallest leaf.
- A client component gets server content as `children`/props, never by importing it.
- Props crossing the boundary must be serialisable: no functions, class instances, symbols.

## Secrets

- `NEXT_PUBLIC_*` is inlined into the bundle: never a key, token, DB URL or webhook.
- Secrets are read only in server components, route handlers, server actions, middleware; the module
  imports `server-only`.
- Never pass a secret, token, internal id or another user's data to a client component prop: props are
  in the HTML payload. Narrow server objects before they cross.

## Route files

- A layout does not re-mount between its children: no per-page state or resettable form there; use
  `template.tsx` for a fresh mount.
- Shared chrome (header, nav, skip link) lives in the layout so it exists in loading and error states.
- Every reachable route exports `metadata`/`generateMetadata`.
- `error.tsx` is a client component with `{ error, reset }`: human copy, a `reset()` retry and a link
  out; never the raw message or stack (log it).
- `notFound()` and `redirect()` throw: never call them inside `try/catch`.

## Route handlers and server actions

- Both are public endpoints: authenticate, authorise and schema-validate input on every request
  (`v1rus-typescript:ts-boundaries-validation`).
- Deliberate status codes and one error body shape; never return a caught exception's message.
- State caching/runtime explicitly in the segment config instead of relying on a version default.
- A mutation that changes a cached page revalidates its path or tag.

## Data

- Independent `await`s go through `Promise.all`; a slow independent section gets its own `<Suspense>`
  with a real skeleton.
- Fetch where the data is used on the server (requests dedupe); never `useEffect`-fetch what the server
  or the query library can load.

## Middleware

- Routing decisions only (auth redirect, locale, rewrite): no DB access, no heavy work.
- Scope it with a `matcher` so static assets skip it.
- It is not authorisation: page, handler and action each check the session themselves.
