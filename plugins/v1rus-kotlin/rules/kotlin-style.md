---
paths:
  - "**/*.kt"
---

# Kotlin Rules

Only what a modern model omits without a reminder; generic idiomatic Kotlin follows the [Kotlin Coding Conventions](https://kotlinlang.org/docs/coding-conventions.html). `commonMain` constraints live in `v1rus-kmp`, presentation and MVI rules in `v1rus-compose`, build scripts in `gradle-style.md`. A clearly established project convention wins.

## Visibility — the narrowest that works

- `private` first (one file or class), then `internal` (the module), `public` only for a deliberate module API. Unsure between `internal` and `public` → `internal`: widening later is free, narrowing breaks callers.
- Applies to top-level functions, extensions, properties, classes, sealed hierarchies, constructors (DI- or factory-built classes get an `internal`/`private` constructor) and `companion object` members.
- Never write the `public` keyword; it is the default.
- In an API module only the intended surface is public; its helpers are still `internal`/`private`.

## Collections — operators over `for`

Prefer the standard-library operator (`filter`, `map`, `sumOf`, `groupBy`, `firstOrNull`, `buildList`, …) to a `for` loop with `if`/`add`. Keep `for` for an early `return` from the enclosing function, several unrelated side effects per iteration, index-and-neighbour access clearer than `zipWithNext`/`windowed`, or a profiled hot path (try `asSequence()` first).

## Named arguments

Name an argument when its meaning is not obvious from the call site: a primitive or literal, several parameters of the same type (name all of that type), and always a lone boolean literal (`setVisible(visible = true)`). Positional is fine for domain-typed arguments (`navigate(destination)`), single obvious arguments (`delay(500)`) and stdlib pairs (`maxOf(a, b)`).

## Empty blocks

Delete calls whose block is empty and means nothing: `apply {}`, `also {}`, `let {}`, `run {}`, `forEach {}`, `onEach {}`, an empty `init {}`. An override that must do nothing keeps its empty body with `// no-op: <reason>`. A required no-op callback (`onClick = {}`) stays only if the API forbids `null`. Empty `catch` is never acceptable: handle, log or remove the `try`.

## Value classes

A `@JvmInline value class` that enforces a constraint validates it: `init { require(value.isNotBlank()) { "…" } }`. No constraint (an opaque server id) → no `init`.

## Nullability and overloads

A nullable receiver or parameter on an extension or top-level function is a design smell: take non-null and let the caller use `?.`, or add an overload. Prefer overloads to one function with nullable/default parameters when the variants behave differently.

## Serialization (kotlinx.serialization)

- Every DTO property has an explicit `@SerialName("wire_name")`: renaming a property must never change the wire format.
- A closed set of wire values is an `enum class` with `@SerialName` per constant, not a raw `String`.

## Architecture

- A use case has one public `operator fun invoke()` (or the project's convention).
- Repository interfaces and domain models live in the domain layer, implementations in the data layer; domain code has no framework dependencies (`kotlinx.coroutines`, `kotlinx.datetime` and serialization annotations allowed).
- Mappers are explicit functions or classes, never logic inside a data class.
- Never expose data-layer types (DTOs, entities) through a repository interface: map to domain models at the boundary.
