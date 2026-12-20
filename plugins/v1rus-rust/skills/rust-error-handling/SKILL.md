---
name: rust-error-handling
description: |-
  Rust error design: thiserror enums per boundary, anyhow with context in binaries, keeping sources, panics vs errors, where an error is mapped and logged. Load when designing an error type or crossing a layer boundary. Not for no_std crates (rust-embedded).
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

## Mapping at an edge

Map errors to the outside world once, at the edge that owns the protocol: HTTP status and body in a
backend crate (`v1rus-rust-backend:rust-backend`), an exit code and one line in a CLI
(`${CLAUDE_PLUGIN_ROOT}/rules/rust-cli.md`), a uniffi error enum at the Kotlin boundary
(`v1rus-rust-android:rust-android`). Log the full chain once, there, and nowhere on the way up.

## Checks

- `?` everywhere instead of `match` + early return boilerplate.
- No `Box<dyn Error + ...>` in public library signatures.
- Tests assert on the variant (`matches!(err, MyError::NotFound { .. })`), not on the message string.
