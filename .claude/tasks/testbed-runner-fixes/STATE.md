# Feature Pipeline State — testbed-runner-fixes

- Feature: v1rus-testbed 1.1.0 — runner fixes from the agent spike (RI-*)
- Mode: manual
- Tier: T3 — scenario/template format and CLI contract change (public contract risk flag), ~7 independent work units in a 6k-line runner, live lab acceptance; long work → mission
- Branch: feature/testbed-core-runner (existing branch, by developer decision; no merge into main, no PR)
- Current phase: confirmation-gate — waiting for the developer to review the plan, then mission launch
- Complexity: 9

## Environment (Phase 0 probe)
- Sources: tracker none · wiki repo docs (docs/design/system-testing.md) + lab findings (~/projects/testbed-lab/findings) · design none · code host gh (github v1rus-dev/v1rus-claude-plugins) · monitoring none · device none (mobile MCP present, not relevant)
- Preflight: green — `python3 -m unittest tests.test_testbed` 145 OK (2 docker tests skipped unless V1RUS_TESTBED_DOCKER_TESTS=1), `scripts/check-plugins.py --all` 0 errors, docker 29.10.1 reachable
- Enabled plugins: v1rus-core, v1rus-kotlin, v1rus-compose, v1rus-kmp, v1rus-android, ast-index, ksrc, strategy-frameworks, design, orca-native-chat
- Stack: python (stdlib-only CLI script in a plugin marketplace)
- Pipeline profile: none — no python profile; conventions from CLAUDE.md, docs/CONVENTIONS.md and the runner itself

## Agent bindings
- requirements gap-check → v1rus-core:expert-reviewer (lens: product), sonnet
- plan → v1rus-core:planner (session model), + v1rus-core:challenger red-team (T3)
- implementation → v1rus-core:implementer (mission steps, sonnet)
- tests → v1rus-core:test-writer / in-step
- verify → v1rus-core:verifier
- review → finalize (mission final session)
- project skills: none

## Checklist
- [x] requirements
- [x] plan              (architecture-plan.md + test-plan.md; security review + red-team folded)
- [x] design            (skipped — no UI)
- [ ] confirmation-gate
- [ ] development
- [ ] tests-written
- [ ] verified
- [ ] quality
- [ ] report

## Test loop log
## Notes
- 2026-12-14: plan reviewed by expert-reviewer (security, review-plan-security.md) and challenger red-team (review-plan-redteam.md); planner revised to 12 steps, one milestone.
- 2026-12-14: developer wants to read the plan before the mission starts; plan committed, mission.json not written yet. On resume: confirmation gate → write mission.json (pause_between_milestones false, no cost cap unless the developer says otherwise) → validate → run --detach → watch.
