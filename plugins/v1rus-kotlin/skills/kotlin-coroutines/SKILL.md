---
name: kotlin-coroutines
description: |-
  Coroutine and Flow rules a model gets wrong: scope ownership per layer, injected dispatchers, main-safe suspend functions, stateIn pairing, cancellation propagation, error mapping, testing. Load when reviewing or planning async Kotlin outside an edit.
---

# Kotlin Coroutines & Flow

The full rulebook is `${CLAUDE_PLUGIN_ROOT}/rules/coroutines.md` — **read it** before writing or
reviewing coroutine or `Flow` code. Same single source as the `path-rules` hook injects on a `.kt`
edit, so it may already be in context.

Generic structured-concurrency basics are deliberately absent; the file covers only the recurring
mistakes. The three that cause production bugs:

- **`CancellationException` must propagate.** Any `catch (e: Exception)` in suspend code rethrows it
  first, and bare `runCatching { }` is banned in suspend code because it swallows cancellation.
- **`retry { }` goes before `catch { }`.** With `catch` first the error is consumed and `retry` never
  runs.
- **`first()` on a `SharedFlow(replay = 0)` or a `Channel` can hang forever.** Wrap in
  `withTimeout`, or use `firstOrNull()` when absence is a valid outcome.

## Testing coroutines

- All test dispatchers in one test share one `TestCoroutineScheduler`, or `advanceUntilIdle()` does not
  reach them.
- Code on `viewModelScope` needs `Dispatchers.setMain(testDispatcher)` before and `resetMain()` after.
- `UnconfinedTestDispatcher` runs eagerly (simplest; assertions see the latest state);
  `StandardTestDispatcher` queues work until `advanceUntilIdle()` / `runCurrent()`, for explicit
  ordering.
- Assert flows with Turbine (`flow.test { awaitItem() … cancelAndIgnoreRemainingEvents() }`); never
  `delay()` or `Thread.sleep()` to wait for coroutines.
