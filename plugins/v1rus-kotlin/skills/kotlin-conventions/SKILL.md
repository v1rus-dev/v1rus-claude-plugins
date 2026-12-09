---
name: kotlin-conventions
description: |-
  v1rus Kotlin conventions a model omits by default: narrowest visibility, collection operators over loops, named arguments, value-class validation, serialization, Clean Architecture layering. Load when writing or reviewing Kotlin outside an edit (the rule is injected on edit).
---

# Kotlin Conventions

The full rulebook is `${CLAUDE_PLUGIN_ROOT}/rules/kotlin-style.md` — **read it** before writing or
reviewing non-trivial Kotlin. It is deliberately a single source: the same file is injected
automatically by this plugin's `path-rules` hook just before any `.kt` / `.kts` edit, so when you
are about to edit Kotlin you may already have it in context.

It documents only what a modern model gets wrong or omits without a reminder. Generic idiomatic
Kotlin — null safety, naming, file organisation — is not in there on purpose; trust the model and
the official [Kotlin coding conventions](https://kotlinlang.org/docs/coding-conventions.html).

The four rules most often violated, so you can catch them without the full read:

- **Visibility is the narrowest that still works.** `private` first, then `internal`, `public` only
  as a deliberate API decision — and never written out, since it is the default.
- **Named arguments** are required for same-typed parameter groups, non-obvious primitives, and
  every lone boolean literal.
- **`@JvmInline value class` wrappers that enforce a constraint carry `init { require(...) }`** —
  the wrapper without the check is the usual omission.
- **Every DTO field carries an explicit `@SerialName`**, and a closed set of wire values is an
  `enum class`, not a raw string.

Related: `${CLAUDE_PLUGIN_ROOT}/rules/coroutines.md` (the `kotlin-coroutines` skill) for anything
`suspend` or `Flow`, and the `gradle-conventions` skill for build scripts.
