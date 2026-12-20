---
name: dart-conventions
description: |-
  Dart/Flutter rules a model omits: context.mounted after await, no BuildContext below widgets, honest nullability, Equatable props, disposal, catch with stack trace, const and widget classes. Load when writing or reviewing Dart outside an edit (the rule is injected on edit).
---

# Dart Conventions

The full rulebook is `${CLAUDE_PLUGIN_ROOT}/rules/dart.md` — **read it** before writing or reviewing
non-trivial Dart. It is a single source: the same file is injected automatically by this plugin's
`path-rules` hook just before any `.dart` edit, so when you are about to write code it is usually already
in context. Read it directly when reviewing, since a review performs no edit and triggers no injection.

It documents only what a modern model gets wrong without a reminder. Generic idiomatic Dart is left to the
model and to `flutter_lints`.

The four that cause production bugs:

- **`context.mounted` after every `await`** in a widget callback. The analyzer catches many paths, not all.
- **Dispose everything you create** — controllers, focus nodes, stream subscriptions. A missing `dispose`
  leaks past navigation.
- **`catch (e, stackTrace)`**, never `catch (e)` alone, and never an empty catch. The stack trace is the
  part you actually need.
- **Nullability mirrors reality.** A field marked non-null because "the server always sends it" turns one
  missing value into a crash for every user at once.

Related: `bloc-conventions` (state, events, effects), `flutter-ui-conventions` (widgets, theming,
accessibility), `flutter-error-handling` (`Result` and `AppError`), and the `v1rus-logging` skill.
