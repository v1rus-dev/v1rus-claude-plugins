---
paths:
  - "**/bloc/**/*.dart"
  - "**/cubit/**/*.dart"
  - "**/*_bloc.dart"
  - "**/*_cubit.dart"
  - "**/*_state.dart"
  - "**/*_event.dart"
  - "**/*_effect.dart"
---

# Bloc rules

Detail and examples in the `bloc-conventions` skill.

- A screen is a `Bloc`; a `Cubit` only for narrow component-local state. Never start a screen as a Cubit.
- State is a native `sealed` union with `Equatable` (no `freezed`), covering loading / content / empty /
  error, plus not-found for a fetched detail. No class of nullable flags.
- Every distinguishing field is in `props`: Bloc drops an `emit` equal to the current state.
- State is a UI model: no `BuildContext`, widget, `Color`, `TextStyle` or data-layer entity.
- One handler per event; extract a private method past a couple of calls.
- Event transformers where concurrency matters: `debounce` for search, `droppable` for submit,
  `restartable` for a superseding query.
- One-shot effects go on a separate effect stream, never into state; effects carry no equality. The Bloc
  emits, the widget performs: no `Navigator`, `ScaffoldMessenger` or router in a Bloc.
- Depend on `domain` interfaces and use cases only: never a repository implementation, a DTO or a raw
  `DioException`.
- Registered as a factory (`flutter-di`); subscriptions, in-flight work and the effect controller are
  closed in `close()`.
