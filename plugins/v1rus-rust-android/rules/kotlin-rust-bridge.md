---
paths:
  - "**/*.kt"
manifest: build.gradle.kts
manifest-any:
  - '(?i)uniffi|cargo|rust|\bjna\b'
---

# Kotlin side of a Rust bridge

Applies to Kotlin in a Gradle module that builds or loads Rust bindings.

- Generated uniffi bindings are never edited by hand: change the Rust export and regenerate (the
  project's Gradle task or script, read from its `CLAUDE.md`).
- Rust calls are synchronous native calls unless exported `async`: call them from an injected
  background dispatcher, never the main thread (`v1rus-kotlin:kotlin-coroutines`).
- Rust objects hold native memory: close them (`use {}` / `close()`; they are `AutoCloseable`) or tie
  them to a lifecycle owner; never rely on GC for a large or resource-owning object.
- The bindings stay behind a Kotlin repository or data source in the data layer; ViewModels and UI
  never see generated types (map to domain models).
- Rust errors arrive as generated exception types: catch them at the repository and map to the
  project's result/error type.
- uniffi bindings need JNA as an Android AAR dependency and `System.loadLibrary`-compatible `.so` names
  per ABI; R8 must keep JNA and the generated classes (rules from the uniffi docs, not invented).
