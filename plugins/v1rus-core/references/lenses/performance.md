# Lens: performance

Resource budgets, critical paths, observable bottlenecks. Judge by what a user or an operator would
actually feel, not micro-optimisation. When code alone cannot settle a suspicion, say so and name
the measurement that would (profiler, trace, benchmark, query plan) instead of asserting.

## Any stack

- **Data access.** N+1 patterns (database, network, any I/O in a loop); unbounded collections
  without pagination; redundant fetches of data already at hand; queries without a usable index;
  fetching whole objects when a few fields are needed.
- **Caches.** No size limit, no eviction, no invalidation, or caches holding objects with a
  lifecycle (framework objects, request contexts).
- **Concurrency.** Blocking the UI thread or the event loop with I/O, heavy computation or
  synchronous waits — always critical. Unbounded parallelism exhausting a pool; shared mutable state
  without synchronisation; check-then-act races; lock-order deadlocks.
- **Hot paths.** Allocation, copying, parsing or logging inside tight loops and per-frame /
  per-request code; work that could be done once done on every call.
- **Network.** Many small requests where one batch would do; no compression on large payloads;
  missing conditional requests (ETag / If-Modified-Since); retries without backoff and jitter;
  connection reuse disabled; response bodies not closed.
- **Plans.** A plan that introduces a hot path, a polling loop, an unbounded list or a sync call
  across a slow boundary without stating its budget.

## JVM / Kotlin / Android / Compose

- Coroutines: CPU work on `Dispatchers.Main`, I/O on `Default`, `runBlocking` on the main thread or
  inside a coroutine, `GlobalScope`, flows collected beyond the lifecycle, launches in a scope that
  outlives the owner.
- Leaks: Activity / Fragment / Context retained by lambdas, inner classes or singletons.
- Compose: unstable parameters causing recomposition; state read higher than needed instead of
  deferred via lambda modifiers; heavy work in composition instead of `remember` / ViewModel;
  lazy lists without `key`; `derivedStateOf` missing where input changes faster than output.
  Deep dives live in the `compose-performance` skill (v1rus-compose).
- Background and battery: wake locks, WorkManager without constraints, polling where push or a
  reactive stream fits, location / sensor listeners at high frequency or never unregistered.
- Libraries: Room without `@Transaction` for multi-step writes or queried on main; image loaders
  decoding full resolution into small views; reflection-based serialisation where codegen
  (kotlinx.serialization) is available; OkHttp/Ktor client recreated per call.
- Measure with: Android Studio Profiler, Perfetto, LeakCanary, Compose compiler reports, Layout
  Inspector recomposition counts, Macrobenchmark — always on a release build.

## Severity anchors

- critical — crash, ANR, OOM, blocked UI thread / event loop, unbounded growth.
- major — visible jank or delay, or cost that grows with data size on a normal path.
- minor — inefficiency only under load or at a scale the project has not reached.

Respect established project patterns unless they are demonstrably the bottleneck.
