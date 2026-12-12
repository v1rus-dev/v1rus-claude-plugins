---
name: ts-boundaries-validation
description: |-
  Runtime validation at I/O boundaries: parse-don't-validate, schema-derived types, strict input vs permissive responses, env parsed once, parse failures, where not to validate. Load when code reads data the program did not create: API clients, handlers, config, storage, queues, URL params.
---

# Boundaries and Runtime Validation

`JSON.parse`, `res.json()` and `process.env` are `any` at runtime; an annotation or `as` on them is
an unverified claim that fails later, in another module.

## Where the boundary is

HTTP responses consumed and requests accepted (body, params, headers); env and config files;
`localStorage` / IndexedDB / cookies / disk caches — including data an **older version of this app**
wrote; queue and bus payloads, `postMessage`, workers, SSE, WebSocket frames; URL, route and CLI
arguments; webhooks and third-party callbacks; raw SQL rows; files, uploads, clipboard.

## Parse, don't validate

```ts
const userSchema = z.object({
  id: z.string().min(1),
  email: z.string().email(),
  createdAt: z.coerce.date(),
});
export type User = z.infer<typeof userSchema>;

export async function fetchUser(id: UserId, signal?: AbortSignal): Promise<User> {
  const res = await http.get(`/users/${id}`, { signal });
  return userSchema.parse(res.body);
}
```

- **The type is derived from the schema**, never written beside it; the two drift silently.
- **Parse once**, in the module that owns the boundary; nothing inward sees the raw shape.
- Default validator: `zod` (shared by browser and server). Adopting it or another still goes through
  `evaluate-dependency`; a different choice is recorded in the project's `CLAUDE.md`.
- **One schema library per project.** A framework's own pipeline (NestJS DTOs with `class-validator`)
  may coexist, but each boundary is validated by exactly one mechanism.

## Strictness direction

- **Input you accept: strict** — reject unknown keys and wrong types, no silent coercion.
- **Responses you do not own: permissive** — validate the fields you use; rejecting unknown keys turns
  their additive change into your outage.
- **Coerce in the schema** (string → `Date`, number, branded id) so the domain never holds a string
  that means a date; comment a lossy coercion.

## Configuration

One module parses the whole environment at startup and exports a frozen typed object; nothing else
reads `process.env`. Fail at boot, never default a required secret to a placeholder, never log the
parsed config (it holds credentials).

## When a parse fails

An expected failure, not a bug: map it to the project's error type at the boundary
(`ts-error-handling`); log once with the field path and without the payload (`v1rus-logging`); never
substitute a default silently; never retry it.

## Where not to validate

Not between internal functions, not in the domain layer (a schema import there makes the domain depend
on transport shape), not twice on the same value.

## Not runtime checks

Type predicates and assertion functions (unchecked; need a test), generated OpenAPI/GraphQL/protobuf
**types** (the server may be ahead of its spec — parse anyway, or generate schemas), `as unknown as T`.
