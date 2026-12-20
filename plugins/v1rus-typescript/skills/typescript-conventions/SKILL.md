---
name: typescript-conventions
description: |-
  v1rus TypeScript rules a model omits: any/as/! as unchecked assertions, schema parse of outside data, discriminated unions with a never guard, satisfies, cause-wrapped errors, floating promises, type-only and deep imports. Load when writing or reviewing TypeScript outside an edit.
---

# TypeScript Conventions

The rulebook is `${CLAUDE_PLUGIN_ROOT}/rules/typescript.md` — **read it** before writing or reviewing
non-trivial TypeScript. The `path-rules` hook injects the same file before any `.ts` / `.tsx` / `.mts` /
`.cts` edit; a review triggers no edit, so read it directly then.

The four most often violated:

- **A type on outside data is a lie**: `JSON.parse`, response bodies, env and storage are parsed at the edge, once.
- **`any`, `as` and `!` switch the checker off** exactly where you are least sure: `unknown` and narrow.
- **A `switch` over a union without a `never` guard** stops covering it the day a variant is added.
- **A floating promise** is a lost error and often a crashed process.

Depth: `ts-project-config`, `ts-type-modelling`, `ts-boundaries-validation`, `ts-error-handling`,
`ts-async`, `ts-package-structure`, `ts-lint-and-format`. React, Node/Nest and monorepo specifics
live in the layers above.
