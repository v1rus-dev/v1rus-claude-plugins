---
name: v1rus-workflow
description: |-
  v1rus gates and testing strategy for code-modifying work: preparation, quality, acceptance and PR gates, complexity bands (tests from 7 up), the L0–L2 pyramid and routing by task type. Load before coding, when deciding on tests, or before calling work done.
---

# Workflow and testing

Gates say *what* must be true before work moves on. How each closes depends on what the project
has: a `/feature` or `/bugfix` run closes most of them internally; otherwise close them with the
building blocks that exist (`finalize`, `check`, `/code-review`, `/simplify`, the `reviewer`,
`expert-reviewer` and `verifier` agents, `gh`). A gate whose ideal tool is missing is still
mandatory: close it with what the project has and say which tool you used.

## Gates

**Preparation — before any implementation.** Collect, research-first:
- **Source of truth** (what "done" means), actually produced, not just named — see the table in
  § Source of truth. What you cannot make yourself → ask, naming what verification loses without
  it. Starting code you have no way to verify is not allowed.
- **Knowledge sources** for the APIs involved (the `v1rus-sources` skill). On a gap, verify
  against the official source; for an unknown solution, run the `research` skill rather than ask.
- **Testability and decomposition**: how the change will be verified, simplifications that make a
  verifiable prototype reachable sooner (§ Testability), and a split if it is too big for one plan.
- **Complexity score 1–10**: proposed by the planner (the `planner` agent or the main session),
  confirmed at the plan gate (automatic unless a stop condition holds; the developer may override).
  It sets testing depth (§ Bands).

Ask your questions here; once sources are gathered, proceed without round-tripping.

**Quality — the `finalize` skill.** After every implementation that wrote code, before calling it
done: review → fix → simplify until nothing above Minor remains, or ESCALATE. A bare `reviewer`
run does not close it, except at tier T1, where one `reviewer` pass plus one fix round is the gate. Skip only for docs-only edits, config without logic, and single-line
mechanical changes.

**Acceptance — it does what it should.** After the quality gate. The author's word is not evidence. `/feature` (T1 and up),
`/bugfix` and missions close it by the `acceptance` skill: a contract of checks agreed before the code, a script that runs them on
the committed code, an independent acceptor, a search for what broke nearby, a generated report; without `v1rus-accept finish` the
task is not finished. Work outside a pipeline is verified against the source of truth by an automated run (the `check` skill or the
`verifier` agent: build + the relevant tests), and closes with a short report in chat: what changed for the user, what was run and what it
showed, what was **not** verified. A medium change first gets one look by a fresh acceptor (`acceptance` skill, *Medium changes*). Quality checks how the code is written, acceptance checks what it does; both
are mandatory. Same exceptions as the quality gate.

**PR promotion.** Never open a PR or promote a draft unless asked. When work is ready, offer a
draft PR and wait (`gh pr create --draft`; `gh pr ready` only on confirmation).

## Bands — complexity sets testing depth

**Tests are written only from complexity 7.** Bands are cumulative. One exception at any score: a bug
fix always gets a regression test that fails before the fix.

| Score | Band | What runs |
|---|---|---|
| 1–6 | build-only | L0 build + L1 static analysis + `finalize`. No tests written. |
| 7–8 | tested | + L2 unit/integration tests on the changed behaviour, written and run |
| 9–10 | critical | + full unit/integration coverage + requirements and plan reviewed + the relevant `expert-reviewer` lenses |

"Simple" is expressed by a low score, never by skipping the strategy. Skipping it entirely needs a
real reason (no code at all).

**Pyramid**, strictly sequential: **L0** build (the affected module, not always the whole repo) →
**L1** static analysis (lint, types, review, dependency audit) → **L2** unit/integration tests.
L0 gates everything; no code change → no L0.

**Public-API floor (bands ≥7 only).** A modified public symbol (Kotlin non-`internal`/`private`,
Swift `public`/`open`, TS `export`) must be exercised by a test. Trivial, no test: pure data
carriers, logic-free builder DSLs, re-exports. A move/rename/import-only change is not a
modification. Matching: `Foo` ↔ `FooTest`/`FooTests`/`Foo.test`, else the symbol in a test of the
same module, else `@CoveredBy("...")`; no match → write a test or annotate trivial before
`finalize` passes.

**Priorities:** P0 release-critical (crash, data loss, security, payment, auth); P1 one test per
AC-N, named after it; P2 one happy path per surface; P3 edges (boundaries, empty, locale/time
zone, large input, races). For a pure-logic surface (API, library, CLI) cover input validation,
state transitions and error paths — the default shape.

**Author fixes broken tests in the same run — non-negotiable.** `@Ignore`/`xit`/`t.Skip` only with
a tracked-issue link in the annotation. No "merge red", no "fix later".

**Disposable checks** are fine below complexity 7 and for a one-off check of a migration or
temporary behaviour: they prove the criterion once and never enter the repository (`acceptance` skill). "No tests written" never means "not proved". Different from the rule above: that one is about others' tests you broke.

**Re-run scope.** Logic, behaviour or signature change → the affected module's tests.
No-logic change (annotations, rename/move, imports, dead code, comments, string resources) → a
compile is enough. Config/markdown only → nothing. Batch review fixes and verify once; full suite
only after the main implementation, after a large change, and before the PR.

**Test infrastructure is the project's.** Runner, task names and commands come from the project's
`CLAUDE.md` or build config. Otherwise infer from root markers (`build.gradle*`, `Package.swift`,
`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, `Makefile`) and block and ask where a
guess could be wrong (Xcode scheme/destination, monorepo module ownership).

## Source of truth

| Type | Use when | Artifact |
|---|---|---|
| Requirements / AC | explicit AC or a clear task | AC list, `requirements.md` in a pipeline task |
| Spec | too big to hold in your head | `docs/specs/<slug>-spec.md` (`write-spec`) |
| Test plan | structured executable cases | `generate-test-plan`, or the `planner`'s `test-plan.md` |
| Design | visual acceptance | Figma or screenshots, reviewed manually |
| Debug artifact | bug fix: the repro is the contract | `.claude/tasks/<slug>/debug.md` |
| Before-state baseline | migration, refactor, "must not change behaviour" | § Baseline |

No source and none feasible → write in the plan the intended behaviour, why there is no formal
source, and the proxy used. The proxy feeds the acceptance gate; it does not bypass it.

## Routing by task type

| Task type | Source of truth | Pyramid | Tests, when the band calls for them |
|---|---|---|---|
| Feature | spec / test plan / AC | L1–L2 | after implementation; first if AC are clear |
| Bug fix | debug artifact | L1–L2 | **failing test first**, then fix (red-green) |
| Tech migration | baseline | L1–L2 | before the migration, as part of the baseline |
| Library bump | baseline | L1–L2 | existing tests pass; fill gaps found |
| Refactor | baseline (tests as proxy) | L1–L2 | before, if coverage has gaps; behaviour 1:1 |
| Infrastructure (network, storage, auth, DI) | spec / requirements | L1–L2 | after implementation |
| UI / design | Figma / screenshots | L0–L1 | — ; visual match reviewed manually |
| Performance | before/after numbers | L0–L2 | baseline before, measured delta after |
| Research | research document | L1 if code produced | — |

Below band 7 the "tests" column is dormant: verification is build + static analysis + quality gate.

## Testability

Tests are written when the coverage approach is clear (a natural boundary: pure function, API
contract) **and** the cost fits the task (no building test infrastructure from scratch for a small
change). Otherwise record the reason in the plan. This governs discretionary scope only; it does
not lift the public-API floor — a prohibitive public symbol becomes a tracked exception
(`@Ignore` with an issue), never a silent skip.

Lower verification cost at planning time: a sample/sandbox app or harness for surfaces that are
hard to reach; logic extracted to a unit boundary instead of driving it through UI; temporary
simplifications that are removed or hardened before `finalize`.

## Baseline

A snapshot of current behaviour, taken **before** any change, detailed enough to prove the
changed system behaves identically.
- Passing tests already cover the behaviour → the suite is the baseline.
- No coverage → capture one: API response shapes, or input → output pairs, in
  `.claude/tasks/<slug>/baseline.md`. Writing tests for the behaviour first satisfies both the
  baseline and the test step.
- Sufficient if someone who has never seen the system could verify the change with it.
- Not a baseline: "it should be fine", a code review, a green build.

## Flows

- **Feature:** preparation (a short plan in the session, or `/feature`, which triages) → implement on
  a `feature/*` branch → quality → acceptance → push the branch; PR only when asked.
- **Bug fix:** repro in `.claude/tasks/<slug>/debug.md` → failing test → fix → quality → acceptance
  (regression test + suite) → push the branch; PR only when asked. The regression test is skipped only through the
  testability rule, as a tracked exception.
