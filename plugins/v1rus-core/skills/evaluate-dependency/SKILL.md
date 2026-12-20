---
name: evaluate-dependency
description: |-
  The gate before a new or bumped library or build plugin enters a build file: identity and role, latest stable version, advisories, current API, then a verdict ADOPT / ADOPT WITH CAUTION / AVOID. Load before adding or bumping a dependency or when asked "should we use X".
---

# Evaluate dependency

A new dependency, a build plugin, or a version bump is a **plan-stage decision**, never an
implementation detail. Prefer what the project already has; otherwise the agent decides with this gate
and records the choice as a `DECISION:` the report lists (`feature-pipeline`, *Decided, not asked*). The plan is not ready, and code must not start, until the four outputs below exist.

Must run without any MCP server: use a Maven dependency-intelligence tool when one is available,
otherwise the ecosystem's own commands and the web, and say which you used. Mark what you could
not establish as **unknown**, never as benign. JVM/Kotlin specifics (reading real source with
`ksrc`, Maven version and advisory lookups, changelog diffs) are in the
`v1rus-kotlin:jvm-dependency-intelligence` skill when that plugin is installed; Rust crates (registry
source, docs.rs, `cargo deny`/`cargo audit`) in `v1rus-rust:rust-deps` when that plugin is installed.

## 1. Identity and role

Exact coordinate (`groupId:artifactId`, plugin id, or `name@registry`), the version considered,
and one line: what it does, why it is needed, why existing dependencies or the standard library do
not cover it. Ambiguous candidate → state the assumption or ask. Several candidates → evaluate as a
batch.

## 2. Signals

- **Freshness:** latest stable, resolved by a tool, never remembered or copied from a snippet. If
  the latest is a pre-release, pick stable and note the gap. Non-Maven: `npm view <pkg> version`,
  `dart pub outdated` / pub.dev, `pip index versions`, `cargo search`, `go list -m -versions`.
- **Advisories** for the chosen version: Maven advisory lookup, `npm audit`, `dart pub` advisories,
  `pip-audit`, `cargo audit`, `govulncheck`, plus the repository's security advisories. Any hit →
  severity, advisory id, fixed-in version.
- **Health:** last release and commit, archived status, release cadence, open/closed issues and
  time to close, license, owner and bus factor, repository.
- **Reputation and adoption:** how practitioners speak about it in the last 12–18 months, and
  whether projects of comparable scale and stack use it. Delegate this web sweep to
  `v1rus-core:researcher` when it would flood the context; weigh sources by tier (the
  `v1rus-sources` skill) — no version, CVE or API claim rests on a single T3/T4 source.
- **Fit:** read the build files; a library that duplicates an existing dependency is an AVOID on
  architecture grounds, however healthy.

## 3. API surface

Read the actual library at the resolved version (JVM: `ksrc`; Android: `android docs`; otherwise
official docs or Context7 per `v1rus-sources`). The plan must use the **current** API, not a
memorised signature. For a bump across a major version, or of a fast-moving library, surface the
breaking changes and migration notes between the old and new version.

## 4. Verdict

- **AVOID** if any holds: an active advisory with no fixed version; archived or effectively
  unmaintained while the code it touches is load-bearing; a license incompatible with a commercial
  closed-source product; functionality already covered by the project or the standard library.
- **ADOPT WITH CAUTION** when usable with a named risk and its mitigation: thin bus factor,
  pre-1.0 API, an advisory with a fixed version to pin to, no public repository.
- **ADOPT** when maintenance, activity, license, adoption and security check out and the role is
  not already covered.

Do not hedge into the middle: if the signals do not support a call, name the signal that would
settle it and get it. A coordinate that cannot be found anywhere is itself a strong AVOID signal.

Plan block (required before approval):

```
Dependency: <coordinate> — role: <one line>
- verdict: ADOPT | ADOPT WITH CAUTION | AVOID — <top reason>
- latest stable: <version> (<advisories or "no advisories">)
- API: studied via <tool>; entry points: <…>
- bump <old> → <new>: <breaking changes or "none in public API">
- risks: [critical|major|minor] <risk> — <mitigation>
- alternatives: <alternative> — <trade-off>; unknowns: <signal — how to settle>
```

## 5. Decide

Show the verdict, the 2–4 signals that drove it and the top risk in chat, then ask how to proceed:
adopt, adopt with mitigation, evaluate an alternative, or drop it. Edit the build file only after
"adopt". At implementation time, confirm the resolved version still matches the plan; never swap
versions silently — report back if the check must be re-run.

Save the block to `.claude/tasks/<slug>/dependency-<name>.md` only for a decision worth
revisiting.
