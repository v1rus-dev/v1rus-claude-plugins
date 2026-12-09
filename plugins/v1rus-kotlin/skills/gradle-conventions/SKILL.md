---
name: gradle-conventions
description: |-
  v1rus Gradle conventions: implementation vs api, version catalogs, convention plugins, build-logic pitfalls (lazy tasks, configuration cache, KSP over kapt). Load when reviewing or planning build scripts outside an edit (the rule is injected on edit).
---

# Gradle Conventions

The full rulebook is `${CLAUDE_PLUGIN_ROOT}/rules/gradle-style.md` — **read it** before editing a
build script. The same file is injected by the `path-rules` hook on any `*.gradle.kts`, `*.gradle`
or `libs.versions.toml` edit.

The load-bearing rule: **`implementation` by default, `api` only when the dependency's types appear
in this module's public surface.** Tightening `api` → `implementation` later is a breaking change for
every consumer that relied on the leak; widening the other way is trivial. When unsure, pick
`implementation` and let a consumer's compile failure tell you to widen.

Two things to check before you edit:

- **Adding a new dependency is a plan-stage decision, not an implementation detail** — the gate's
  outputs (identity, latest-stable version, vulnerability scan, API study) must already exist. See the
  `evaluate-dependency` skill; if the library has not been vetted, use `evaluate-dependency` first.
- **A convention plugin or an upstream module may already provide it transitively.** Check before
  adding a coordinate to a leaf module.

For reading a dependency's real source instead of guessing its API, use `ksrc` (`ksrc --help`) rather
than digging through the Gradle cache — reading `.gradle/` and `.m2/` is forbidden.
