---
paths:
  - "**/*.rs"
manifest: Cargo.toml
manifest-any:
  - '^\s*(uniffi|jni|ndk|ndk-context|android_logger|android-activity)\s*[.=]'
  - '^\[.*dependencies\.(uniffi|jni|ndk|ndk-context|android_logger|android-activity)\]'
---

# Rust FFI rules (crates exposed to Android via uniffi or JNI)

The exported surface is an API consumed by Kotlin: design it like one. Depth: `rust-android` skill.

- **uniffi first** (proc-macros: `uniffi::setup_scaffolding!()`, `#[uniffi::export]`,
  `#[derive(uniffi::Record | Enum | Object | Error)]`). Hand-written JNI only where uniffi cannot go
  (a callback into an Android API with a `JNIEnv`, a hot path measured to need it).
- **The boundary is narrow and owned**: exported types live in one `ffi`/`api` module that maps to and
  from the domain; domain types do not derive uniffi traits. No generics, lifetimes or borrowed data in
  exported signatures: records by value, objects as `Arc<Self>`.
- **Objects are shared**: `#[derive(uniffi::Object)]` methods take `&self`; interior state behind
  `Mutex`/`RwLock` or atomics, since Kotlin may call from any thread. Never hold a lock while calling a
  foreign callback.
- **Errors**: each fallible export returns `Result<T, E>` with `E` a `#[derive(uniffi::Error)]` enum
  (becomes a Kotlin exception); messages carry no secrets. No `anyhow` across the boundary.
- **No panics across the boundary**: uniffi turns a panic into an internal exception, which is still a
  bug; never `panic = "abort"` in a profile used for uniffi builds (the catch stops working). JNI
  exports wrap their body in `catch_unwind` and throw a Java exception instead.
- **JNI specifics**: `#[unsafe(no_mangle)] extern "system" fn Java_<pkg>_<Class>_<method>` (edition
  2024), `// SAFETY:` on every block, local references released in loops (`with_local_frame`), never
  cache a `JNIEnv` across threads (attach via `JavaVM`).
- **Async**: an exported `async fn` becomes a Kotlin `suspend fun`; tokio-based futures need
  `#[uniffi::export(async_runtime = "tokio")]`. Long blocking work is never exported as a sync call the
  UI thread could make.
- **Logging** goes to logcat (`android_logger` or a tracing-android layer), initialised once from an
  exported `init` function; never `println!`.
