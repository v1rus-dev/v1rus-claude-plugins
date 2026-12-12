---
paths:
  - "**/*.cs"
---

# C# rules

Only what a model omits without a reminder; analyzers and `.editorconfig` own the rest. Request
pipeline in `aspnetcore.md`, EF Core in `efcore.md`. A clearly established project convention wins.

## Async

- No `async void` outside event handlers; background work is a hosted service, not an unawaited call.
- Never block: no `.Result`, `.Wait()`, `.GetAwaiter().GetResult()` in app or request code.
- Every cancellable async method takes a `CancellationToken` last and **passes it down** (EF Core,
  `HttpClient`, `Task.Delay`). An accepted-but-ignored token is a bug.
- No `ConfigureAwait(false)` in app code (library code only); no `Task.Run` around async or I/O calls.
- Independent awaits in a loop → `Task.WhenAll`, except on a `DbContext`. `ValueTask` only for a
  measured hot path, awaited once.

## Nullability and types

- Never silence a nullable warning with `!`; if truly warranted, comment why.
- Annotations mirror what the source really produces; JSON, config and DB values can be null whatever
  the type says — validate at the boundary.
- Strongly typed ids (`record struct OrderId(Guid Value)`) instead of several same-typed primitives.

## Collections

- Enumerate an `IEnumerable<T>` parameter once, or take `IReadOnlyCollection<T>`.
- `IQueryable<T>` never leaves the class that owns the query.
- Public surfaces expose `IReadOnlyList<T>` / `IReadOnlyDictionary<K,V>`, not mutable collections.

## Time and culture

- `DateTimeOffset` for instants, `DateOnly`/`TimeOnly` for calendar values; never `DateTime.Now`.
- Inject `TimeProvider` (.NET 8+); never read the clock statically.
- Identifiers, keys, paths, headers: `StringComparison.Ordinal`/`OrdinalIgnoreCase` explicitly
  (`StartsWith`, `IndexOf`, `Compare`, `ToUpper` are culture-sensitive). Machine payloads format and
  parse with `CultureInfo.InvariantCulture` or `"O"`.

## Exceptions

- Expected failures (validation, not found, conflict, upstream 4xx) are a `Result`, not a throw
  (`dotnet-error-handling`).
- `throw;` not `throw ex;`; wrap with `innerException`.
- No `catch (Exception)` that continues, except at the process boundary, and it logs.
- `OperationCanceledException` is not an error: no error log, no 500, let it propagate.

## Disposal and state

- Dispose what you created (`using`/`await using`); never dispose an injected dependency.
- Never `new HttpClient` or dispose one: typed clients from `IHttpClientFactory`.
- Dispose `CancellationTokenSource`, linked ones especially.
- Static mutable state is immutable or a concurrent collection.

## Equality

- `record` for values crossing a boundary, `class` for entities with identity; record members `init`.
- Override `GetHashCode` with `Equals`; no hash over mutable fields.

## Logging

- `ILogger<T>` with message templates, never interpolated strings; no `Console`/`Debug`/`Trace`.
- No secret, token, connection string or personal datum in a log, exception message or `ProblemDetails`.
