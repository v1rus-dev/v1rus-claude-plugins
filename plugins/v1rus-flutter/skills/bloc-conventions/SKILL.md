---
name: bloc-conventions
description: |-
  Flutter state management: Bloc for screens, Cubit for component state, sealed Equatable state unions, event transformers, one-shot effects on a separate stream. Load when creating or reviewing a Bloc, Cubit, state, event or effect, or when a screen must navigate or show a snackbar.
---

# Bloc Conventions

The rules are `${CLAUDE_PLUGIN_ROOT}/rules/bloc.md`, injected before any bloc/cubit/state/event/effect
edit; **read it** when reviewing, since a review triggers no injection. This skill adds the reasoning
and the shapes.

## Bloc for screens, Cubit for components

A screen is a `Bloc`: its whole interaction surface is one greppable sealed event union (the analogue of
MVI `Intent → State`), and only a Bloc has event transformers. A `Cubit` is for narrow component state
with no event vocabulary (an expand toggle, a filter chip row, a sheet's internal step). Starting a
screen as a Cubit "for now" means rewriting its API and every call site later.

## State is a sealed union

Native `sealed` + `Equatable` (no `freezed`, see `flutter-codegen`), so "loading and error at once" cannot
be represented:

```dart
sealed class OrderListState extends Equatable {
  const OrderListState();
  @override
  List<Object?> get props => const [];
}

final class OrderListLoading extends OrderListState { const OrderListLoading(); }
final class OrderListEmpty extends OrderListState { const OrderListEmpty(); }

final class OrderListContent extends OrderListState {
  const OrderListContent(this.items);
  final List<OrderUi> items;
  @override
  List<Object?> get props => [items];
}

final class OrderListError extends OrderListState {
  const OrderListError(this.error);
  final AppError error;
  @override
  List<Object?> get props => [error];
}
```

Bloc drops an `emit` equal to the current state, so a field missing from `props` means a screen that does
not rebuild and nothing failing loudly. `AppError` and every UI model reachable from state carry value
equality for the same reason. State holds preformatted UI values; colours and text styles come from the
theme at render time.

## Events

Sealed `Equatable` classes (`bloc_test` and transformers compare them), one handler each registered with
`on<Event>(_handler)`. Pick the transformer deliberately: `debounce` for search input, `droppable` for a
submit button, `restartable` for a superseding query; the wrong one is the usual cause of duplicate calls
and out-of-order results.

## One-shot effects: a separate stream

Navigation, snackbars, closing a sheet, haptics happen once; in state they replay on every rebuild and
after restoration. The base class in `core`:

```dart
// core/bloc/effect_bloc.dart
abstract class EffectBloc<E, S, F> extends Bloc<E, S> {
  EffectBloc(super.initialState);
  final _effects = StreamController<F>.broadcast();
  Stream<F> get effects => _effects.stream;
  void emitEffect(F effect) => _effects.add(effect);

  @override
  Future<void> close() {
    _effects.close();
    return super.close();
  }
}
```

Effects are a sealed union **without** `Equatable`: two identical messages in a row are two events the user
must see. The screen subscribes once (a small `EffectListener` widget in `core`) and switches
exhaustively:

```dart
onEffect: (context, effect) => switch (effect) {
  OrderListShowMessage(:final text) => context.showSnack(text),
  OrderListOpenDetails(:final id) => OrderDetailsRoute(id: id).push(context),
},
```

Effects are fire-and-forget: never awaited, never a source of state. Tests assert the state sequence and
the effect stream separately (`flutter-testing`).
