# Lens: architecture

Boundaries, contracts, coupling, cohesion, dependency direction. Platform-agnostic: the same
principles hold for mobile, backend, web and desktop. Read the module layout and build files first
(`settings.gradle.kts`, `build.gradle.kts`, `package.json` workspaces, `go.mod`, `*.csproj`, …);
`ast-index deps`, `dependents`, `api`, `hierarchy` answer most structural questions in one call.

## What to check

- **Dependency direction.** Dependencies point inward: domain imports no framework, platform, UI
  or persistence types. Two modules depending on each other, directly or through a cycle, is critical.
- **Public surface.** Module APIs expose contracts, not implementation types (DTOs, entities, ORM
  rows, framework classes). An implementation type in a public signature is a leaked boundary.
- **Interface shape.** Repository interfaces follow domain needs, not the database schema or the
  REST payload. Interfaces too broad for their callers (ISP) or so granular that every caller needs
  five of them.
- **Responsibility placement.** Business rules in a ViewModel / controller / component instead of
  the domain layer; data classes with framework annotations used as domain entities.
- **Abstraction cost.** Use cases that only forward to a repository, interfaces with one
  implementation and no test or platform reason, layers added "for the future" — over-engineering is
  a finding just like a missing boundary. Premature decomposition is as harmful as a monolith.
- **Dumping grounds.** `common` / `shared` / `utils` / `core` modules collecting unrelated code that
  everything depends on.
- **Plan reviews.** For a plan, look for structural risk rather than implementation detail: a new
  module without a stated owner and boundary, a cross-module change that is not called out, a public
  contract changed without its consumers listed, migration order that leaves the build broken.

## Severity anchors

- critical — violated dependency direction, cycle, domain on framework, implementation type in a
  public API, a plan whose structure cannot be built as described.
- major — god module, overly broad interface, missing boundary that will hurt at the project's
  stated scale.
- minor — a better shape worth considering now, or a pattern to watch as the project grows.

## Do not flag

- Textbook violations that are deliberate, documented trade-offs at the project's scale.
- Style or naming preferences presented as architecture.
- Missing abstractions that YAGNI justifies.
- Anything that requires adding a dependency: recommend it only after the `evaluate-dependency` gate, and name what the project already has that could do instead.

When a module graph explains the finding better than prose, add a small ASCII diagram with the
offending arrow marked.
