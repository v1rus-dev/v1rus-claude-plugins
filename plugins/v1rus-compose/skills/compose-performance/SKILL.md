---
name: compose-performance
description: |-
  Jetpack Compose performance and stability: jank, slow startup, excess recomposition, unstable types, lazy lists, modifiers, effects, R8, Baseline Profiles, CI stability gates. Use for any Compose perf symptom or audit; routes to the matching reference.
---

# Compose Performance

Router for Compose performance work. Read the one reference that matches the symptom; read
`references/auditing-compose-performance.md` only for a broad audit.

Source: adapted from [skydoves/compose-performance-skills](https://github.com/skydoves/compose-performance-skills)
by Jaewoong Eum, Apache-2.0 — see `NOTICE`.

## Ground rules

- **Measure release, never debug.** Debug builds run Compose without R8 and with Live Literals;
  their numbers are fiction. Release + R8 + a real device, Macrobenchmark `FrameTimingMetric` /
  `StartupTimingMetric`.
- **100 % skippability is not the goal.** Compiler reports are diagnostics; the goal is frame time
  and startup time on a device.
- **One cause per fix, re-measure after each.** Rank issues by frequency × cost (a hot `LazyColumn`
  row beats a one-off settings screen), not by compiler-report severity.

## Flow: Measure → Diagnose → Fix → Verify

1. **Measure** — release build with R8, Baseline Profile in place, baseline numbers recorded
   before any code change.
2. **Diagnose** — Compose Compiler reports (release), Layout Inspector recomposition counts,
   runtime tracing for release; turn symptoms into named causes.
3. **Fix** — the targeted reference below; minimal diff; re-run 1–2 after each fix.
4. **Verify** — regenerate the Baseline Profile, compare against the baseline, lock it in with a
   CI stability gate.

Full checklist and audit report template: `references/auditing-compose-performance.md`.

## Symptom → reference

| Symptom / task | Reference |
|---|---|
| Broad sluggishness, perf sprint, "where do I start", written audit | `references/auditing-compose-performance.md` |
| Numbers measured on debug; release-mode measurement setup | `references/testing-compose-in-release-mode.md` |
| R8 / ProGuard config for a Compose app | `references/configuring-r8-for-compose.md` |
| Slow cold start, first scroll; Baseline Profiles, Macrobenchmark | `references/generating-baseline-profiles.md` |
| Which composables recompose and why (Layout Inspector) | `references/debugging-recompositions.md` |
| Recomposition tracing in release builds (`@TraceRecomposition`) | `references/tracing-recompositions-at-runtime.md` |
| Recomposition cascades from a root composable (IDE plugin) | `references/visualizing-recomposition-cascades.md` |
| Compiler reports: `classes.txt`, `composables.txt` | `references/diagnosing-compose-stability.md` |
| Why the compiler judged a type stable / unstable / runtime | `references/understanding-stability-inference.md` |
| Fixing unstable types (`@Immutable`, `@Stable`, stability config, immutable collections) | `references/stabilizing-compose-types.md` |
| Strong Skipping Mode, lambda memoization, `@DontMemoize`, `@NonSkippableComposable` | `references/using-strong-skipping-correctly.md` |
| Live stability feedback in the IDE | `references/using-stability-analyzer-ide-plugin.md` |
| CI gate that fails on stability regressions | `references/enforcing-stability-in-ci.md` |
| Scroll / animation / drag values read in composition | `references/deferring-state-reads.md` |
| `derivedStateOf`: when it helps, when it is overhead | `references/choosing-derivedstateof.md` |
| `LazyColumn` / grids: jank, keys, `contentType`, `animateItem()` | `references/optimizing-lazy-layouts.md` |
| Lazy prefetch tuning, `LazyLayoutCacheWindow` | `references/configuring-lazy-prefetch.md` |
| `SubcomposeLayout`, `BoxWithConstraints`, `Scaffold` measure cost | `references/avoiding-subcomposition-pitfalls.md` |
| Wrong paint/click/clip area from modifier order | `references/ordering-modifier-chains.md` |
| Custom modifiers, `Modifier.composed` → `Modifier.Node` | `references/migrating-to-modifier-node.md` |
| `collectAsState` → `collectAsStateWithLifecycle`, `Flow` parameters, conflation | `references/collecting-flows-safely.md` |
| Choosing `LaunchedEffect` / `DisposableEffect` / `SideEffect`, stale callbacks | `references/using-efficient-effects.md` |

Library and tool versions inside the references were verified when the source was written;
resolve current versions before relying on them.
