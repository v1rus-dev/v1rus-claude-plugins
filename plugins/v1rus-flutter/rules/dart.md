---
paths:
  - "**/*.dart"
---

# Dart & Flutter rules

Only what a model omits without a reminder; generic idiomatic Dart is left to `flutter_lints` and the
analyzer. Bloc files also get `bloc.md`. A clearly established project convention wins.

## Async and `BuildContext`

- After every `await` in a widget callback, check `context.mounted` before touching the context; the
  analyzer misses contexts captured into locals or helpers.
- `BuildContext` never enters a Bloc, repository or anything in `core`/`data`/`domain`: return data or an
  effect instead.
- A future is either awaited or wrapped in `unawaited(...)` on purpose.
- `Future.wait` keeps only the first error; collect results individually when partial failure matters.

## Null safety and types

- Nullability on a DTO or model mirrors what the source actually sends, not what it "always" sends.
- `!` needs a reason; prefer patterns, `??` or restructuring. No `as` without a guarantee: use
  `if (x case final T t)`.
- `dynamic` stops at the deserialisation boundary (`Map<String, dynamic>` converted at once).

## Equality and immutability

- Anything compared, keyed, put in a `Set` or emitted as Bloc state extends `Equatable` with **every**
  distinguishing field in `props`: no model generator here, so a missing field is a state that compares
  equal to a different one and a screen that never rebuilds.
- Collections in state are never mutated in place: build a new list and emit it.

## Resources

- Dispose or cancel every controller, `FocusNode`, `StreamController` and `StreamSubscription` you create,
  in `dispose()` / `close()`.

## Errors and logging

- No `print`/`debugPrint`: the project's logger (`v1rus-logging`).
- `catch (e, stackTrace)` and pass both on; no empty or log-less default-returning `catch`; `rethrow` or
  `Error.throwWithStackTrace`, never a fresh `throw e`.
- `DioException` (including Retrofit's), Drift and `PlatformException` are mapped to `AppError` inside
  `data` and never leave it (`flutter-error-handling`).

## Widgets

- `const` constructors and literals wherever possible; extract widget **classes**, not `_buildX()` methods.
- No computation, I/O or `await` in `build`.
- Dynamic lists: `ListView.builder` with a stable `key` per item.
- Colours, typography, spacing and durations from theme tokens; every user-visible string, fallbacks
  included, from resources (`flutter-ui-conventions`, `flutter-localisation`).
