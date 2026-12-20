# v1rus-rust-android

Bridge layer between a Rust core and an Android app. Depends on `v1rus-rust` **and** `v1rus-android`
(which pulls `v1rus-compose`, `v1rus-kotlin`, `v1rus-core`): it is the seam between the two stacks and
is true for neither alone, the way `v1rus-fullstack` is the seam between node and react.

```
claude plugin install v1rus-rust-android@v1rus-dev
```

| Component | Applies to | Covers |
|---|---|---|
| `rules/rust-ffi.md` | `.rs` in crates whose `Cargo.toml` depends on `uniffi`, `jni`, `ndk`, `android_logger` | uniffi-first, narrow owned boundary, thread-safe objects, error enums, no panics across, JNI safety, async exports, logcat |
| `rules/kotlin-rust-bridge.md` | `.kt` in Gradle modules whose `build.gradle.kts` mentions uniffi, cargo, rust or JNA | generated code untouched, calls off the main thread, closing native objects, bindings behind the data layer |
| `skills/rust-android` | | build pipeline (targets, cargo-ndk, library-mode bindgen, Gradle wiring, JNA), 16 KB alignment, size, R8, symbols, threads and async, JNI fallback, testing, logging |

Kotlin, Compose and Android rules come from their own layers unchanged. A Rust core shared with iOS
through uniffi (KMP or native Swift) is not covered yet.

No agents, no commands: see `v1rus-rust`.
