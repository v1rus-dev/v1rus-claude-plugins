---
name: ts-perf-profile
description: |-
  Measuring JS/TS performance: CPU and heap profiles, event-loop delay, memory growth, slow startup, slow tsc compile. Load when a slowdown or leak has been observed; not for speculative optimisation without a measurement.
---

# Performance investigation

Measure first and report numbers; follow [reference/profiling.md](reference/profiling.md). One change at
a time, re-measure. For a deeper review hand the finding to `v1rus-core:expert-reviewer` with lens
`performance`.
