---
name: v1rus-sources
description: |-
  Which source to trust for an external library, SDK or platform API: trust tiers, per-stack source routing, and the mandatory API check before writing code against a library. Load before coding against a library, when a version or signature is in doubt, or to cross-check a claim.
---

# Sources

## Verify the API before code

Before any Edit/Write that calls an external library, check the API against the version the
project pins. Training data and existing project code only show a stale, partial slice of the API;
memorised signatures are never a source. Default is **S1 + S2 together**. S1 alone only with a
stated reason: stable stdlib, a symbol already confirmed at the same pinned version, or trivial
use (data-class constructor, enum value, constant).

Two roles, often in parallel: **API truth** (signatures, semantics, types) and **guides** (the
currently recommended way, migrations). Project code shows style and pinned versions, not API
truth.

## Routing by stack

| Stack | API truth | Guides |
|---|---|---|
| Android / Jetpack / AGP | `ksrc` + `android docs` | `android docs` + bundled Android CLI skills (`android skills find`) when the CLI is installed |
| JVM / Kotlin / KMP / Gradle | `ksrc` | web search |
| Compose Multiplatform | `ksrc` + Jetpack Compose docs of the same major.minor | JetBrains docs and GitHub release tables |
| SwiftUI / Swift | Apple docs MCP when connected, else developer.apple.com | Apple sample code, WWDC |
| Other (TS, Python, Go, Rust, C#, Dart) | Context7 → official docs | Context7 → web search |

- Compose Multiplatform core follows Jetpack Compose by major.minor, but Material3 and navigation
  artifacts have their own numbers and can lag androidx — check each artifact's version.
- Must check both roles: Ktor 3, Room (KMP), SQLDelight, kotlinx.serialization/datetime, Hilt,
  Koin, Compose Multiplatform, Material3, AGP 8+, KSP, Firebase Android (BoM 34+ dropped KTX),
  Navigation 3, and any non-trivial Compose/SwiftUI screen (what is recommended now, not only
  what exists).
- Known issues live in: Jetpack Compose → Google IssueTracker (not GitHub); Compose Multiplatform →
  GitHub `JetBrains/compose-multiplatform`; SwiftUI → Apple Developer Forums.
- Never WebFetch rendered GitHub pages; use `raw.githubusercontent.com`.
- One failed Context7 `resolve-library-id` → stop, do not chase synonyms.
- The toolset varies per session: discover what is connected (`ToolSearch`), use every relevant
  channel, and say which channel class was unavailable instead of silently degrading.

## Trust tiers

| Tier | What | Examples |
|---|---|---|
| S1 | the artifact itself | `ksrc`, project code at the pinned version, release artifact |
| S2 | vendor docs, changelogs | `android docs`, Context7 for official libraries, vendor changelog |
| S3 | aggregated / AI-generated | Context7 for community libraries without vendor docs |
| S4 | random web | blogs, StackOverflow, tutorials |

Memory (`MEMORY.md`, recalled facts) is not a tier: a pointer where to look, never the fact.

- Source version ≠ project version → flag it; do not use it without a cross-check.
- S3 never stands alone for a signature or version. S3/S4 older than a year in an evolving stack is
  suspect. No version stated, undated, or not reproducible in `ksrc` → drop one tier.
- Conflicts: S1 vs S2 → follow S1 and tell the developer (a bump goes through
  `evaluate-dependency`); S1/S2 beat S3/S4; two S2 disagree → the newer vendor changelog wins,
  otherwise ask.
