---
name: dotnet-pipeline-profile
description: |-
  Binds the /feature pipeline to a C# / ASP.NET Core backend: project vocabulary, plan sections, which convention skill owns what, request pattern, tests, dotnet build/test verification, finalize checklist. Loaded by the pipeline agents, not for general .NET questions.
---

# Pipeline profile — C# / ASP.NET Core

The pipeline agents (`planner`, `designer`, `implementer`, `test-writer`, `verifier`) and the `finalize` skill are stack-agnostic. This profile is the **vocabulary** they use on a
.NET backend project: what the projects are called, what the plan must cover, where tests go, which
convention skill owns which rule.

Two boundaries that matter:

- **Pipeline mechanics are not here.** Phase order, gates, complexity bands, artifact names, commit
  discipline and resume live in the `feature-pipeline` skill. This file never repeats them.
- **The project still owns the names.** The real solution layout, project names, target framework and the
  build/test/migration commands come from the target project's `CLAUDE.md`, its `.sln` and its
  `Directory.Build.props`. Read those first; never guess a command.

## Stack identity

Markers: a `*.sln` or `*.slnx`, `*.csproj` files, `Program.cs` with a `WebApplicationBuilder`,
`appsettings.json`, `Directory.Build.props` / `Directory.Packages.props`. Backend only — there is no UI
surface in this layer, so a design phase is usually skipped and the API contract takes its place.

## Layer vocabulary

| Project | Holds |
|---|---|
| `src/<Product>.Api` | `Program.cs` (the only composition root), endpoint modules per resource, request/response records, middleware, filters, auth policies, the `DomainError` → `ProblemDetails` mapping, OpenAPI |
| `src/<Product>.Application` | use-case classes with one `Handle` entry point, their command/query and result types, validators, the **port interfaces** Infrastructure implements |
| `src/<Product>.Domain` | entities with behaviour, value objects, the `DomainError` hierarchy, `Result`, invariants |
| `src/<Product>.Infrastructure` | `DbContext`, `IEntityTypeConfiguration<T>`, migrations, repository implementations, typed HTTP clients, caching, messaging, clock binding |
| `tests/` | `<Product>.UnitTests`, `<Product>.IntegrationTests`, `<Product>.ArchitectureTests` |

Hard boundaries (enforced by project references plus the architecture tests, not by review): `Domain`
references nothing — no EF Core, no ASP.NET Core; `Application` references `Domain` only and declares the
ports it needs; `Infrastructure` implements those ports and is referenced by `Api` **only for
registration**; no project references `Api` except an integration-test project.

## `architecture-plan.md` — stack sections

Use these in place of the generic layer sections:

```
## 3. Domain changes            (entities and their invariants, value objects,
                                new DomainError cases and their stable codes)
## 4. Application changes       (use-case classes + command/query/result types, validators,
                                new port interfaces, where the transaction boundary sits)
## 5. Infrastructure changes    (EF Core mappings, a migration if the schema changes,
                                repository/port implementations, typed HTTP clients, caching)
## 6. Api changes               (endpoint module + route group, request/response contracts,
                                auth policy, status codes, the Result → ProblemDetails mapping,
                                OpenAPI impact and whether the change is breaking)
## 7. Wiring                    (the AddXxx registration extension + its call from Program.cs,
                                new options classes bound and ValidateOnStart, new health checks,
                                new configuration keys and where their values come from)
```

Self-questions the plan must answer for this stack: does the change keep `Domain` free of EF Core and
ASP.NET Core; is every new dependency injected with the right lifetime and does anything scoped end up
inside a singleton; does every new async path take and forward a `CancellationToken`; does a schema change
come with a reviewed migration **and** a migration test; is the failure expected (a `Result`) or a defect
(an exception); does the endpoint change break an existing client, and if so does it need a new version.

## Convention skills by area

| Area | Skill |
|---|---|
| project layout, dependency direction, where a class belongs | `dotnet-architecture` |
| endpoints, contracts, middleware order, validation, auth policies | `aspnetcore-api` |
| `Result`, `DomainError`, `ProblemDetails`, exception handler | `dotnet-error-handling` |
| EF Core mappings, queries, migrations, repositories | `efcore-persistence` |
| service lifetimes, registration, captive dependencies, background services | `dotnet-di` |
| `IHttpClientFactory` typed clients, resilience, outbound auth | `dotnet-http-clients` |
| options pattern, validation at startup, secrets | `dotnet-configuration` |
| `ILogger` templates, scopes, OpenTelemetry, health checks | `dotnet-observability` |
| C#-level rules: async, nullability, culture, time, disposal | `csharp-conventions` |
| `Directory.Build.props`, central package management, analyzers | `dotnet-analysis` |
| tests | `dotnet-testing` |

Name the applicable ones in the plan so the implementing agent invokes them; invoke them yourself before
writing non-trivial endpoint or persistence code. If a skill is absent in the current environment,
proceed — never hard-depend on one.

## Request-handling pattern

**Minimal APIs organised as endpoint modules**: one static class per resource exposing
`Map<Resource>Endpoints(this IEndpointRouteBuilder)`, a route group carrying the prefix, tags, auth policy
and filters, and **named static handlers** — never inline lambdas. A handler binds, calls exactly one
Application use case, and maps the `Result` to a typed result or a `ProblemDetails`. Controllers are used
only in a codebase that already has them.

A **use case** is a class with one public `Handle(command, ct)`, injected directly into the endpoint —
there is no mediator by default; cross-cutting concerns are endpoint filters, middleware and DI
decorators. A pass-through use case that forwards one call to one port should not be created.

Expected failures are a `Result` with a `DomainError`; exceptions are for defects and infrastructure
faults and are mapped once by the global `IExceptionHandler`.

## API-contract mapping (in place of a design spec)

There is no UI here, so `v1rus-core:designer` normally does not run. The equivalent artifact is the **API
contract**: route, method, request and response records, status codes per outcome, the `code` value of
every `DomainError` the endpoint can return, the auth policy, and paging defaults. Map it onto the
project's existing conventions — the existing route prefix and version, the existing envelope for a
collection, the existing `ProblemDetails` extensions — before proposing a new shape. Discover them with
`ast-index` rather than inventing a second style.

## Tests

- Location: **`tests/<Product>.UnitTests`** mirroring the source folders (`<Type>Tests.cs`),
  **`tests/<Product>.IntegrationTests`** for anything crossing the pipeline or the database,
  **`tests/<Product>.ArchitectureTests`** for the dependency-direction rules.
- Framework: **xUnit**. Unit tests construct the class with fakes and never use a container.
- Integration: **`WebApplicationFactory<Program>`** over the real pipeline with a **Testcontainers**
  database — never the EF in-memory provider. Replace an external with `RemoveAll<T>()` first.
- In what is worth a test assert the failure paths too: the `DomainError` cases that do harm, the `ProblemDetails` status and `code`.
- A schema change requires a **migration test**; `TimeProvider` is faked, never waited on.
- Detail: `dotnet-testing`.

## Verification

`v1rus-core:verifier` runs the full build and tests; commands come from the project's `CLAUDE.md`, the
`.sln`/`.slnx`, `Directory.Build.props`, `global.json`, `.config/dotnet-tools.json` (local `dotnet-ef`)
and `compose.yaml` (what integration tests need). If none documents a choice that matters (which test
project, whether a database must be up), it reports `blocked` instead of guessing. Order — an earlier
failure makes later results meaningless:

1. `dotnet restore`, `dotnet build`: with `TreatWarningsAsErrors` this is the compile **and** the
   static-analysis gate; a warning is a FAIL (`dotnet-analysis`).
2. `dotnet format --verify-no-changes` when CI runs it; report style findings apart from test failures.
3. `dotnet test` at the scope the change warrants: unit project before integration project.
4. Integration tests need a container runtime; without one that level is **skipped, not passed**.

- A schema change: `dotnet ef migrations add <Name>` into Infrastructure with Api as startup project,
  then **read the generated `Up`/`Down`**. Never apply a migration to a database outside the test harness;
  never migrate a deployed database from application startup.
- No `--no-build` over a stale tree, no test filter that hides failures. Never read `bin/` or `obj/`.

## Convention skills the implementer loads

No engineer agent ships with this layer: `v1rus-core:implementer` writes all four projects, working
inside-out (entity and invariants → port + use case → EF configuration + repository → endpoint and
contracts → registration → configuration → tests), and loads the skill that owns each area from the
table above. A new package is a plan-stage decision through `evaluate-dependency`, added to
`Directory.Packages.props` only. The implementer's report calls out every new migration, configuration
key and change to an existing HTTP contract.

## Finalize stack checklist

On top of the generic cleanup: every new service registered in the right `AddXxx` extension and called
from `Program.cs`, with a lifetime that survives `ValidateScopes`; no scoped dependency captured in a
singleton, middleware constructor or background service; every async path takes and forwards a
`CancellationToken`; no `.Result` / `.Wait()` / `async void`; no EF entity or domain entity on the wire;
every endpoint carries an explicit auth policy or an explicit `AllowAnonymous`; errors leave as
`ProblemDetails` with no exception detail; new settings bound to an options class with `ValidateOnStart`
and no secret in `appsettings.json`; a new package added to `Directory.Packages.props` only, with the
version resolved through the dependency gate; the migration read and checked in; `dotnet build` clean with
warnings as errors.

## Typical expert reviews to flag

Lenses for `v1rus-core:expert-reviewer`: `security` for auth, tokens, a new public endpoint, anything touching secrets, raw SQL or file
upload; `performance` for a new query on a large table, an N+1 risk, a new outbound call in a hot
path or new background work; `architecture` when the change crosses project boundaries, adds a
project reference or introduces a new port. There is no UI surface, so the UX half of `product` does not apply —
the API contract review is part of the `architecture` lens here.
