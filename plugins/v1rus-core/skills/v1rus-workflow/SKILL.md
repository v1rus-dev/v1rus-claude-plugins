---
name: v1rus-workflow
description: |-
  v1rus gates and testing strategy for code-modifying work: preparation, quality, acceptance and PR gates, complexity bands (tests from 7 up), when tests run and which are worth writing, the L0–L2 pyramid, routing by task type. Load before coding, when deciding on tests, or before calling work done.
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
| 9–10 | critical | + the failure paths of that behaviour + requirements and plan reviewed + the relevant `expert-reviewer` lenses |

The band says whether tests are written, *Which tests are worth writing* says which.

"Simple" is expressed by a low score, never by skipping the strategy. Skipping it entirely needs a
real reason (no code at all).

**Pyramid**, strictly sequential: **L0** build (the affected module, not always the whole repo) →
**L1** static analysis (lint, types, review, dependency audit) → **L2** unit/integration tests.
L0 gates everything; no code change → no L0.

## Which tests are worth writing

The single definition; plans, reviews and agents refer to it and never ask for more.

- **Critical behaviour**: what costs the user or the business when it breaks unnoticed. Money, login and permissions, data that can
  be lost or corrupted, the main scenario of an acceptance criterion, state and concurrency that are easy to get wrong, a
  public contract others build on.
- **A found bug** keeps its regression test, at any complexity.
- **No duplicates**: what another test already proves, at any level, gets no second one. A test of the caller covers the callee.
- **Simple things get no test**: getters, plain mappers, delegation, data carriers, DI wiring, constants, layout. No test per class, per
  method or per criterion for its own sake.
- Failure and edge cases are planned when they can really happen and would do harm, not to complete a matrix.

**Public API (bands ≥7).** A modified public symbol with critical behaviour is exercised by a test, its own or a caller's. Everything
else in a public API is simple by the rule above and needs neither a test nor an annotation.

**Priorities** order the tests that are worth writing: P0 crash, data loss, security, payment, auth; P1 the main scenario of a criterion; P2 the rest.

## When tests run

The single definition too. The point: each test run answers a new question; the same answer is not bought twice.

| Moment | What runs |
|---|---|
| in the middle of the work | compile, lint. No tests |
| the end of a step (the end of a piece of work) | once: the build, and only the tests of the critical behaviour this step changed. Nothing critical → no tests |
| a red test | fix it, then rerun only what failed |
| the end of a milestone (a task without milestones: after the implementation) | the whole suite, once |
| after fixes of a review | only the tests these fixes can affect, not the whole suite again |
| the end of a mission (a task without milestones: before it is reported) | the whole suite and the slow tests (device, end-to-end, load), once, mandatory |

- A task without milestones has one whole-suite run for both ends when nothing but review fixes came in between; the slow tests it has
  run in that same pass, or are reported as not run.
- The red run of a regression test before the fix is a proof, not a test run in the middle of the work: it stays.
- In a mission the runner runs the suite and the slow tests itself; sessions never do. A plan states them in `mission.json` (`feature-pipeline` skill, 3a).
- Less running never means less proof: the ends are mandatory, a test is never weakened, and what did not run is reported as not verified.

**Author fixes broken tests in the same run — non-negotiable.** `@Ignore`/`xit`/`t.Skip` only with
a tracked-issue link in the annotation. No "merge red", no "fix later".

**Disposable checks** are fine below complexity 7 and for a one-off check of a migration or
temporary behaviour: they prove the criterion once and never enter the repository (`acceptance` skill). "No tests written" never means "not proved". Different from the rule above: that one is about others' tests you broke.

**Re-run scope.** When a run is due (*When tests run*): logic, behaviour or signature change → the tests it can affect.
No-logic change (annotations, rename/move, imports, dead code, comments, string resources) → a
compile is enough. Config/markdown only → nothing. Batch review fixes and verify once.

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
change). Otherwise record the reason in the plan: critical behaviour that cannot be tested is reported as not verified, never
skipped silently.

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
  (regression test) → push the branch; PR only when asked. The regression test is skipped only through the
  testability rule, as a tracked exception.
