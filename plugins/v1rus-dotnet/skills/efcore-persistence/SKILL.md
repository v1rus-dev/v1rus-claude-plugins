---
name: efcore-persistence
description: |-
  EF Core persistence: DbContext and configurations in Infrastructure, repository contract, unit of work and transactions, no-tracking projections, Include and split queries, concurrency tokens, migrations as a deploy step. Load when mapping an entity, writing a query or repository, or a migration.
---

# EF Core Persistence

The per-file rules are `${CLAUDE_PLUGIN_ROOT}/rules/efcore.md` — injected automatically before an edit to
a `DbContext`, a configuration, a migration or a repository, and read directly when reviewing. This skill
is the design layer above them.

## Where it lives

Everything EF Core is in **`Infrastructure`**: the `DbContext`, the configurations, the migrations, the
repository implementations. `Domain` entities are plain classes with behaviour and **no EF attributes**
(`dotnet-architecture`) — the moment a `[Column]` appears in `Domain`, a storage decision has become a
domain decision.

```
Infrastructure/Persistence/
  AppDbContext.cs
  Configurations/OrderConfiguration.cs, OrderLineConfiguration.cs
  Repositories/OrderRepository.cs
  Migrations/
```

Mapping is one `IEntityTypeConfiguration<T>` per entity, applied with
`modelBuilder.ApplyConfigurationsFromAssembly(typeof(AppDbContext).Assembly)`. A growing `OnModelCreating`
is the alternative to avoid: it becomes the file everyone edits and nobody reads.

Persistence-only concerns that the domain must not carry — a private backing field for a collection, a
shadow property, an owned-type mapping for a value object, the concurrency token — are expressed in the
configuration, which is exactly what it is for.

## The repository contract

A repository takes and returns **domain types**, and it materialises. It does not return `IQueryable`,
does not take an `Expression<Func<T, bool>>` from the caller, and does not expose the `DbContext`:

```csharp
public interface IOrderRepository            // declared in Application/Orders/Ports
{
    Task<Result<Order>> GetAsync(OrderId id, CancellationToken cancellationToken);
    Task<IReadOnlyList<Order>> ListForCustomerAsync(CustomerId id, Paging paging, CancellationToken cancellationToken);
    void Add(Order order);                    // no await — the write happens at SaveChanges
}
```

A leaked `IQueryable` is executed by a caller who does not know a connection is involved, possibly after
the scope is disposed, and lets an outer layer compose a predicate the provider cannot translate. A
predicate parameter is the same leak in a narrower shape.

**Read-heavy queries do not have to go through a repository.** A query handler in `Application` that needs
a projection for one screen can take a narrow read port implemented in `Infrastructure`
(`IOrderReadStore`) and return a DTO — better than growing the aggregate repository a method per screen.
What does not change: the query is written in `Infrastructure`.

## Transactions and the unit of work

`SaveChangesAsync` is called **once per request**, by the use case, at the end — one call is one
transaction. A repository that saves inside each method turns one logical operation into several
transactions, and a partial failure leaves the data half-written.

```csharp
public async Task<Result<OrderId>> Handle(CreateOrderCommand command, CancellationToken cancellationToken)
{
    var order = Order.Create(command.CustomerId, command.Lines);
    orders.Add(order);
    await unitOfWork.SaveChangesAsync(cancellationToken);   // the only commit
    return order.Id;
}
```

An explicit `BeginTransactionAsync` is needed only when more than one `SaveChanges` or a raw command must
commit together — and with a retrying execution strategy configured (`EnableRetryOnFailure`), a manual
transaction **must** be wrapped in `strategy.ExecuteAsync(...)`, or a retry replays half of it.

## Reading and writing

The per-query rules (no-tracking, projection, `Include`, split queries, translatable predicates,
bulk `Execute*`, parameterised SQL) are in the rule file. Beyond them:

- Paging is `OrderBy` + `Skip`/`Take`; `Skip` without a deterministic order returns overlapping pages.
- Case-insensitive matching is a collation in the mapping, not `StringComparison` in a `Where`.
- Load, mutate, save. Never construct a detached entity with an existing id and `Update` it: that writes
  every column and clobbers concurrent changes.
- Concurrency token: `IsRowVersion()`, or `xmin` on PostgreSQL; the conflict becomes a 409
  (`dotnet-error-handling`).

## Migrations

Review rules are in the rule file. Beyond them:

- **Never migrate at application startup** in a deployed environment: instances race and there is no
  rollback. Migration is a deployment step (`dotnet ef database update`, an idempotent script or a
  one-shot job); a dev-only `MigrateAsync` sits behind an explicit environment check.
- A schema change that data depends on gets a **migration test**: create the database at the previous
  migration, seed, migrate, assert the data survived (`dotnet-testing`).
- Rolling deployments need additive-first changes: add the column, deploy the writer, backfill, remove
  the old column in a later release.

## Registration

`AddDbContext<AppDbContext>` registers it **scoped** — which is what it must be (`dotnet-di`). Do not
register it as a singleton to "save allocations", and do not resolve it inside a singleton. `AddDbContextPool`
is a performance option, not a lifetime change, and it requires that the context has no injected
per-request state.

Connection strings come from configuration, never from a literal, and never from `appsettings.json` in a
deployed environment (`dotnet-configuration`).
