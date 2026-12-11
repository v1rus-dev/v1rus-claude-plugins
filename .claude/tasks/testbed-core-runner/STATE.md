# Feature Pipeline State — testbed-core-runner

- Feature: Testbed slice 1 — core runner and backend surfaces
- Mode: manual
- Tier: T2 — new CLI contract and a large new script across runner, demo and tests; no risk flag beyond the public CLI
- Branch: feature/testbed-core-runner (from design/system-testing)
- Current phase: quality
- Complexity: 9 (critical band)

## Environment (Phase 0 probe)
- Sources: tracker none · wiki repo docs (docs/design/system-testing.md) · design none · code host gh · monitoring none · device mobile-mcp (not relevant)
- Preflight: green — `python3 -m unittest discover -s tests` 174 OK; `scripts/check-plugins.py --all` 0 errors (96 pre-existing description warnings); local python 3.14, no python3.9 binary (3.9 compatibility checked via ast feature_version)
- Enabled plugins: v1rus-core, v1rus-kotlin, v1rus-compose, v1rus-kmp, v1rus-android, ast-index, ksrc, strategy-frameworks, design, orca-native-chat
- Stack: python (plugin tooling scripts)
- Pipeline profile: none — no profile for Python tooling; conventions from CLAUDE.md, docs/CONVENTIONS.md and scripts/v1rus-mission + tests/test_mission.py

## Agent bindings
- Requirements gap-check → v1rus-core:expert-reviewer (lens: product) — core
- Plan + test plan → v1rus-core:planner — core
- Implementation → v1rus-core:implementer — core
- Test writing → v1rus-core:test-writer — core
- Build / test run → v1rus-core:verifier — core (no profile)
- Code review → v1rus-core:reviewer — core
- Expert review → v1rus-core:expert-reviewer — core
- Project skills: none

## Checklist
- [x] requirements
- [x] plan              (architecture-plan.md + test-plan.md)
- [x] design            skipped — no UI, no Figma
- [x] confirmation-gate
- [x] development     (P1–P7, implementer in 3 chunks)
- [x] tests-written     (115 tests; late-signal bug found and fixed: Interrupts.ignore_after_interrupt)
- [x] verified          (291 tests OK, docker 115 OK, check-plugins 0 errors, validate strict, py3.9 ast)
- [ ] quality           (review round 1: 21 findings fixed; re-review of fixes pending)
- [ ] report

## Test loop log
## Notes
- 2026-12-11: gap-check (expert-reviewer product), red-team and critic (challenger) passes folded into requirements.md; developer chose own model + compose source, spike after slice 1; assumptions approved.
- 2026-12-11: plan reviewed by expert-reviewer security (1 critical, 6 major) and architecture (5 major) per the critical band; all findings adopted, plan revised by planner.
- Confirmation: auto (T2, complexity 9) — no one-way door, no goal ambiguity or anomaly; every plan assumption (A1–A14) is reversible inside the branch.
