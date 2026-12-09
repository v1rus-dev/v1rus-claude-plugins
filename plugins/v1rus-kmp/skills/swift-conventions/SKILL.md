---
name: swift-conventions
description: "v1rus rules for non-UI Swift on the iOS/macOS side of a KMP project: Kotlin interop via SKIE, layer boundaries and error mapping, actors and @MainActor placement, Swift Testing. Load before writing or reviewing Swift services, repositories, models or their tests."
---

# Swift Conventions

Non-UI Swift: services, repositories, data sources, domain models, mappers, DI, tests. SwiftUI views
are the `swiftui-conventions` skill.

Read before writing code — the non-obvious rules a model omits by default:

- `${CLAUDE_PLUGIN_ROOT}/references/swift-concurrency.md` — `@MainActor` placement, `Task.detached`,
  `nonisolated`, cancellation bridging, `AsyncStream` cleanup, `@unchecked Sendable`, Swift 6 strict mode.
- `${CLAUDE_PLUGIN_ROOT}/references/swift-testing.md` — `@Suite` freshness, `#require` vs `#expect`,
  parallel isolation, fakes over mocks, bounded `AsyncSequence` tests.

## Before writing

Read 2–3 existing services / repositories end-to-end and match: architecture (MV, MVVM, TCA), DI
(`swift-dependencies`, Factory, init injection), error type, test framework, module layout (SPM
packages vs Xcode targets). Project conventions win over everything below. Detect the build once:
`Package.swift` → `swift build`; otherwise `xcodebuild` (XcodeBuildMCP when connected), scheme from
`xcodebuild -list`. Run SwiftLint if the project uses it.

## KMP boundary

- The Swift side never edits `commonMain` Kotlin. A change to the shared contract is flagged, not made.
- Consume Kotlin through SKIE mappings, not hand-written ObjC bridging:

  | Kotlin | Swift via SKIE | Without SKIE |
  |---|---|---|
  | `suspend fun` | `async throws` | completion handler + continuation |
  | `Flow<T>` | `AsyncSequence` | callback + cancel handle |
  | `sealed class` / `sealed interface` | exhaustive `enum` | class hierarchy + casting |
  | `data class` | read-only struct | `NSObject` subclass |

- Without SKIE the ObjC bridge cannot express generics, default arguments, sealed types, top-level
  functions or value classes — wrap them in `iosMain` behind a narrow surface instead.

## Layers

- Build inside-out: domain model → DTO + mapper → repository → service / use case.
- Domain types are `Sendable` value types; a repository holding mutable state is an `actor`.
- `@MainActor` belongs on UI-facing types, not on services and repositories by default.
- `URLError`, `DecodingError` and persistence errors never cross the data → domain boundary: map them to
  the project's typed error (`throws(DomainError)` / `Result<T, DomainError>`). No silent `catch` —
  every caught error is mapped or rethrown.
- Visibility follows the project: `package` for cross-target API inside an SPM package, `public` only
  for cross-package surface, `internal` otherwise.

## Tests

Pick the framework the project already uses (build file → existing tests → the module's neighbours).
With no signal: Swift Testing on toolchain ≥ 5.9, otherwise XCTest. Never introduce a new framework or
a mocking library without asking — handwritten fakes are the default.
