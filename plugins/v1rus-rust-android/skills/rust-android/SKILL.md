---
name: rust-android
description: |-
  Rust core in an Android app: uniffi proc-macro exports and Kotlin bindgen, cargo-ndk builds per ABI, jniLibs and Gradle wiring, JNA, 16 KB page alignment, release size, logcat, JNI fallback, testing both sides. Load when adding, building or reviewing a Rust-to-Kotlin bridge.
---

# Rust ⇄ Android bridge

Rules injected on edit: `${CLAUDE_PLUGIN_ROOT}/rules/rust-ffi.md` (Rust crates using uniffi/jni/ndk) and
`${CLAUDE_PLUGIN_ROOT}/rules/kotlin-rust-bridge.md` (Kotlin in the module that loads the bindings). The
Android side otherwise follows `v1rus-android` (`android-conventions`, `android-data-layer`). Crate,
module, task and ABI names come from the project's `CLAUDE.md`; check the uniffi version in `Cargo.lock`
and its manual for that version before using an API (`v1rus-rust:rust-deps`).

## Shape

```
rust/ (or crates/)       workspace: domain + core crates, one bridge crate (crate-type cdylib + lib)
  bridge/src/lib.rs      uniffi::setup_scaffolding!(); the exported surface only, mapping to the core
android/ (Gradle)        a :rust or :core-bridge Android library module: jniLibs + generated Kotlin
```

The bridge crate is the only one Kotlin sees; the core crates stay plain Rust, testable on the host.

## Build pipeline

1. Targets: `rustup target add aarch64-linux-android armv7-linux-androideabi x86_64-linux-android`
   (the ABIs the project ships; `i686` only if it still does), listed in `rust-toolchain.toml` `targets`.
2. Native libs: `cargo ndk -t arm64-v8a -t armeabi-v7a -t x86_64 -o <module>/src/main/jniLibs build
   --release -p <bridge>`. `cargo-ndk` must be installed and `ANDROID_NDK_HOME` (or the SDK's ndk)
   found; missing → say so, never install system-wide unasked.
3. Bindings: `cargo run -p <bridge> --bin uniffi-bindgen generate --library <path to built .so>
   --language kotlin --out-dir <module>/build/generated/uniffi` (library mode reads the metadata from
   the built library; the project holds a tiny `uniffi-bindgen` bin). Generated or committed: whatever
   the project does; never both.
4. Gradle: one task per step registered with `tasks.register` and wired before the variant's JNI merge
   and Kotlin compile, the generated dir added to the source set. Names from the project, never guessed.
5. Kotlin dependency: JNA as an AAR (`@aar`) in the bridge module, version through
   `v1rus-core:evaluate-dependency`.

## Release concerns

- **16 KB page size**: Play requires 16 KB-aligned native libraries for current target SDKs; a recent
  NDK aligns by default, an older one needs `-C link-arg=-Wl,-z,max-page-size=16384` in the target's
  rustflags. Verify the current requirement in the Android docs (`v1rus-android:android-cli`).
- **Size**: release profile `lto = true`, `codegen-units = 1`, `strip = true`, `opt-level = "s"` or
  `"z"` if measured; **not** `panic = "abort"` with uniffi.
- **R8**: keep rules for JNA and the generated package (from the uniffi docs).
- **Symbols**: keep unstripped `.so` files (or `debug = "line-tables-only"` builds) for crash
  symbolication, uploaded the way the project's crash reporter expects.

## Threads, async, lifetimes

- A sync export blocks the calling Kotlin thread: Kotlin calls it on an injected IO dispatcher.
- `async fn` exports become `suspend fun`; a tokio-dependent future needs
  `#[uniffi::export(async_runtime = "tokio")]`; otherwise keep one runtime in a `OnceLock` inside the
  bridge, never one per call.
- Callbacks into Kotlin (`#[uniffi::export(callback_interface)]` / foreign traits) may arrive on any
  thread; the Kotlin implementation is thread-safe and never touches UI directly.
- Objects are `Arc`-backed; Kotlin closes them (`use {}`) or ties them to a lifecycle owner.

## JNI without uniffi

Only for what uniffi cannot express. `jni` crate, `extern "system"` exports named
`Java_<package>_<Class>_<method>` with `#[unsafe(no_mangle)]`, `catch_unwind` around every body and a
thrown Java exception on error, `JavaVM::attach_current_thread` from Rust-spawned threads, local frames
in loops, global refs released.

## Testing

- Rust: the core and the bridge mapping tested on the host with `cargo test` (no device).
- Kotlin: repositories over the bindings tested in `src/test` against a fake of the generated
  interface (uniffi generates `<Object>Interface` types); real-library tests are instrumented and opt-in.
- Smoke: one instrumented test or a manual run that loads the library on each shipped ABI, when the
  project has a device or emulator; otherwise report it as not run.

## Logging

`android_logger::init_once` (or a tracing layer that writes to logcat) in an exported `init` called once
from `Application.onCreate`; tag = the app's log tag; no secrets.
