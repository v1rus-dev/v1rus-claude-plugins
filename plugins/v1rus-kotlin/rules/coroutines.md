---
paths:
  - "**/*.kt"
---

# Kotlin Coroutines & Flow — Non-Obvious Rules

Only the mistakes a modern model makes without a reminder; basics follow the [kotlinx.coroutines guide](https://kotlinlang.org/docs/coroutines-guide.html). UI collection (`viewModelScope`, `stateIn` + `collectAsStateWithLifecycle`) is in `v1rus-compose`; testing coroutines is in the `kotlin-coroutines` skill.

## Scope ownership

- Use cases and repositories own no scope: they suspend and inherit the caller's, so the caller controls cancellation.
- Work that must outlive a screen (a write the user may navigate away from) runs in an injected application-scoped `CoroutineScope`, never one created inside the class.

## Dispatchers and main-safety

- Inject `CoroutineDispatcher` through the constructor (`@IoDispatcher private val dispatcher`); a hardcoded `Dispatchers.IO` makes the class untestable.
- Every data/domain `suspend fun` is main-safe: it switches with an internal `withContext(dispatcher)`; callers never wrap it.

## Flow operators

- `flowOn(dispatcher)` affects only upstream operators: apply it once, at the producer.
- `retry { }` goes before `catch { }`; with `catch` first the error is consumed and `retry` never runs.

## Indefinite suspension

`first()`, `single()` and `Channel.receive()` wait until something arrives. On `SharedFlow(replay = 0)`, a `Channel` or a cold flow that may not emit, wrap in `withTimeout` (or `tryReceive()`); `StateFlow` is safe. Use `firstOrNull()` when absence is a valid outcome.

## Cancellation

- Every `catch (e: Exception)` or `Throwable` in suspend code rethrows `CancellationException` first (`catch (e: CancellationException) { throw e }`).
- Never bare `runCatching { }` in suspend code: it swallows cancellation. Rethrow it in `onFailure`, or use `try`/`catch`.
- `withContext(NonCancellable)` only inside `finally`, for cleanup that must finish during cancellation; anywhere else it breaks cooperative cancellation.

## Errors at layer boundaries

Never leak `HttpException`, `SQLiteException` or other implementation exceptions past the data layer: map them to the project's error type or `Result<T>` at the data → domain boundary.
