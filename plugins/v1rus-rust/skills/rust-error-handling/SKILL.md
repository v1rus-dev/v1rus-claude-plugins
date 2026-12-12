---
name: rust-error-handling
description: |-
  Rust error design: thiserror enums per boundary, anyhow with context in binaries, keeping sources, mapping domain errors to HTTP responses, panics vs errors. Load when designing an error type, crossing a layer boundary, or mapping errors to an API.
---

# Rust Error Handling

## Which error type where

| Code | Error type |
|---|---|
| Domain / library crate | a `thiserror` enum per module boundary; variants a caller can act on |
| Application / use cases | its own enum wrapping domain errors (`#[from]`) plus infrastructure failures as an opaque variant |
| Infrastructure adapters | map driver errors (`sqlx::Error`, `reqwest::Error`) into the port's error at the adapter edge; never leak them upward |
| `main`, CLI glue, tests, scripts | `anyhow::Result` with `.context(...)` / `.with_context(|| ...)` |

- A variant exists only if some caller handles it differently. "Everything else" is one variant
  (`Internal(#[source] anyhow::Error)` or a boxed source), not ten.
- Keep the chain: `#[from]` or `#[source]`; never stringify an error (`e.to_string()`) into another one.
- Error messages are lowercase, no trailing period, describe what failed — not "an error occurred".
- `Display` never contains secrets or full request bodies.

## Expected failure vs bug

- Expected (not found, validation, conflict, upstream down): `Result`.
- Broken invariant: `panic!`/`expect` with the invariant stated. Do not turn bugs into `Result` variants
  nobody can handle.

## Mapping at the HTTP edge (axum)

- One `ApiError` type implementing `IntoResponse`; handlers return `Result<T, ApiError>`.
- Map each application error to a status once, in that `IntoResponse` / `From` impl: not found → 404,
  validation → 400/422 with field details, conflict → 409, unauthorised → 401/403, everything else → 500.
- 500 responses carry a generic body; the full chain is logged once with `tracing::error!(error = ?e)`
  at that point — not logged and re-returned at every layer.
- Prefer a problem-details JSON shape (`type`, `title`, `status`, `detail`) when the project has no
  existing envelope.

## Checks

- `?` everywhere instead of `match` + early return boilerplate.
- No `Box<dyn Error + ...>` in public library signatures.
- Tests assert on the variant (`matches!(err, MyError::NotFound { .. })`), not on the message string.
