---
name: flutter-testing
description: |-
  Tests in a Flutter project: bloc_test state sequences with effects asserted separately, mocktail and handwritten fakes, widget tests per screen state, Dio adapter stubs, a Drift migration test per schema bump. Load when writing, fixing or reviewing Dart tests.
---

# Flutter Testing

Whether tests are written at all is decided by the complexity band (`v1rus-workflow`); this skill covers
how they are written when warranted.

## Layout and naming

- `test/` mirrors `lib/`: `lib/data/repositories/order_repository_impl.dart` →
  `test/data/repositories/order_repository_impl_test.dart`.
- A file that has tests has one test file, `<name>_test.dart`. One `group` per class, one `test` per behaviour.
- Test names state the behaviour, not the method: `emits error state when repository fails`.

## Doubles

- **`mocktail`** for collaborators whose calls you assert (an API client, a repository interface). No
  code generation, no `build_runner` step.
- **Handwritten fakes** when the double carries behaviour — an in-memory `TokenStorage`, an in-memory
  repository backed by a `List`. A fake with behaviour is more readable than five `when(...)` stubs, and it
  is reusable: keep them in `test/fakes/` and reuse rather than re-inventing per test.
- Register fallback values for custom types used in `any()` matchers in `setUpAll`, or matcher failures
  surface as confusing type errors.

## Blocs

`bloc_test` asserts the **exact emitted sequence** — that ordering is the contract:

```dart
blocTest<OrderListBloc, OrderListState>(
  'emits loading then content when orders load',
  setUp: () => when(() => repository.getOrders()).thenAnswer((_) async => Ok(orders)),
  build: () => OrderListBloc(repository),
  act: (bloc) => bloc.add(const OrderListStarted()),
  expect: () => [
    const OrderListLoading(),
    OrderListContent(orders.toUi()),
  ],
);
```

- The sequence assertion **is** the equality test: it passes only because state and everything reachable
  from it carry value equality (`Equatable`, every distinguishing field in `props` — `bloc-conventions`).
  A state comparison that fails for no visible reason is usually a missing `props` entry, and one that
  passes when it should not is usually a state that omits the field being changed.
- In a bloc worth a test cover the **error path** too: `Err(<AppError case>)` in, error state out. A bloc test suite
  with only happy paths tests nothing that breaks in production.
- **Effects are asserted separately** from state — collect from the `effects` stream and assert what was
  emitted (`bloc-conventions`). An effect asserted through state means the effect was wrongly put in state.
- Use `wait` / `skip` deliberately for debounced events rather than sprinkling real delays.
- **Never `Future.delayed` or `sleep` to wait for a bloc.** Use `bloc_test`'s scheduling, `fakeAsync`, or
  await the emitted stream.

## Widgets

- Widget tests cover the **states**, not the pixels: loading shows a progress indicator, error shows the
  retry affordance and the back affordance, empty shows the empty copy, content shows the items.
- Provide a fake Bloc (`mocktail` mock of the Bloc, or a real Bloc with fake repositories) through
  `BlocProvider`. Wrap in the app theme so token lookups do not throw.
- Find by semantics or key, not by literal text where the string is localised — a localisation change must
  not break an unrelated test.
- **Golden tests are opt-in**, not the default: they are valuable for `design_system` components and
  expensive and flaky for full screens across platforms. If used, pin the font and rendering setup so they
  are reproducible in CI.

## Data layer

- API clients: a Retrofit client over a `Dio` whose adapter is stubbed (a mocked `HttpClientAdapter` or
  `DioAdapter`) returning canned payloads — mock the transport, not the generated client, so DTO
  deserialisation is exercised. Assert the mapping DTO→entity and the mapping of each failure to its
  `AppError` — the error mapper deserves its own test, since it is what every screen's error state depends
  on.
- Repositories: doubles for the API interface (`mocktail` on `OrderApi` — the generated implementation is
  not the unit under test here) and the database; assert `Ok`/`Err` and the caching decision.
- **Drift migrations: every `schemaVersion` bump gets a migration test** — build the database at version N,
  migrate, assert data survived. Drift ships schema-verification tooling for this. This is the one place
  where "it compiles" proves nothing (`flutter-persistence`).

## Running

Commands come from the project's `CLAUDE.md` (usual shape: `flutter test [path]`, `dart analyze`, which
also runs `import_lint` when configured). Scope the run to the change (`check`); long runs go to
`v1rus-core:verifier`, after codegen when an annotated source or `.arb` file changed
(`flutter-pipeline-profile` § Verification).
