---
paths:
  - "**/*DbContext.cs"
  - "**/Migrations/**/*.cs"
  - "**/Migrations/*.cs"
  - "**/*Configuration.cs"
  - "**/*Repository.cs"
---

# EF Core rules

Detail in the `efcore-persistence` skill.

- A `DbContext` is scoped and used by one operation at a time: never `Task.WhenAll` over one context,
  never captured by a singleton.
- Reads not written back are `AsNoTracking()` and projected with `Select` to what is needed.
- Lazy loading off; explicit `Include` or projection. Several collection `Include`s →
  `AsSplitQuery()` deliberately.
- Repositories return materialised entities or DTOs, never `IQueryable`.
- Predicates stay translatable: no C# method calls or culture-sensitive comparisons inside `Where`.
- Every async call takes the `CancellationToken`; one `SaveChangesAsync` per unit of work.
- `ExecuteUpdateAsync`/`ExecuteDeleteAsync` bypass the change tracker, concurrency tokens and
  interceptors; loaded entities go stale.
- Raw SQL only parameterised (`FromSql` interpolation), never concatenated into `FromSqlRaw`.
- Read every generated migration's `Up`/`Down` (a rename often emits drop + add); never edit an
  applied migration; no `EnsureCreated` outside throwaway tests.
- One `IEntityTypeConfiguration<T>` per entity; no EF attributes on domain types.
- Concurrency tokens on contested rows; `DbUpdateConcurrencyException` → 409.
- Manual transaction with a retrying execution strategy: wrap it in `strategy.ExecuteAsync`.
- Storage failures are mapped to a domain error here; no driver exception leaves Infrastructure.
