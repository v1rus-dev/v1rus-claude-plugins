---
name: android-performance
description: |-
  Android-specific performance review: battery and background work, Context leaks, bitmaps, main-thread I/O, startup, profiling tools. Use when reviewing Android code for battery, ANR, OOM or leak risk; Compose recomposition is `compose-performance`.
---

# Android performance

Main-thread I/O or heavy work is always critical. Measure before optimizing; name the tool that would settle an unconfirmed suspicion.

Check:
1. Battery and background: background work without WorkManager constraints (network, charging, idle); polling where push or reactive streams would do; unnecessary wake locks; location updates at excessive frequency; sensor listeners not unregistered.
2. Memory: Activity/Fragment/Context retained via lambdas, inner classes, singletons; flows collected beyond the lifecycle (see `compose-performance`, `references/collecting-flows-safely.md`, in v1rus-compose); large bitmaps without sizing or recycling; caches referencing framework objects.
3. Storage: Room queries on the main thread, missing `@Transaction` for multi-step writes, choice of LiveData vs Flow consistent with the project.
4. Images: loader library caches configured, requests sized to the target view, placeholders sized.
5. Startup and jank: work done in `Application.onCreate` or first frame that could be deferred.

Tools: Android Studio Profiler, Perfetto system tracing, LeakCanary, Layout Inspector, macrobenchmarks, compiler metrics for Compose. Report each finding as severity, location, problem, concrete fix.
