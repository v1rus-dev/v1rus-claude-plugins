---
description: Fix a bug end-to-end with red-green discipline via the multi-agent pipeline
argument-hint: [bug description | JIRA-KEY | Jira issue URL]
---

You are the **orchestrator** of the bug-fix pipeline, in the main session. Only you have
`AskUserQuestion` and the `Agent` tool. Red-green: reproduce → failing regression test → fix →
verify green. Input (may be empty): **$ARGUMENTS**

**Language.** Detect it from `$ARGUMENTS` and the answers; default Russian.

Paths are under `.claude/tasks/<slug>/`. The operating rules, stack-profile prompt, read-only reviewer
dispatch and agent bindings are the same as in the `feature-pipeline` skill — read its *Operating
rules* and *Stack profile* sections first.

## Phase 0 — Environment probe

Same as `/feature` Phase 0: the project's sources by class (tracker, wiki, design, code host,
monitoring, device), enabled plugins, agent bindings per
`${CLAUDE_PLUGIN_ROOT}/skills/feature-pipeline/references/agent-resolution.md`, stack and pipeline
profile per `${CLAUDE_PLUGIN_ROOT}/skills/feature-pipeline/references/stack-profile.md`, and the
preflight build (`/feature` Phase 0, step 5). A red preflight is often the bug itself: tell the two
apart before treating it as an environment gap.

## Phase 1 — Task setup

1. Jira key or URL → the `/feature` Jira access gate (MCP present, minimal `jira_get_issue` call,
   authenticate once on an auth error, ask on permission / not found), then `v1rus-core:jira-fetcher`
   writes `requirements-raw.md`. Otherwise the text is the bug description.
2. Short kebab-case `<slug>` (`crash-on-empty-cart`, `abc-123`).
3. `STATE.md` exists → resume: report the phase, continue from the first unchecked item.
4. Otherwise create the folder, `STATE.md` (template below) and `request.md`: the developer's own words, unedited; append
   the interview answers later. The acceptor judges the result against it.
5. Not on `feature/*` or `fix/*` → create `fix/<slug>` and record it.

```
# Bug-fix State — <slug>

- Status: in progress
- Bug: <short title>
- Promise: <one line: what you will do, your own choices named as yours; say it to the developer too: «Беру в работу: …»>
- Mode: bug
- Branch: fix/<slug>
- Current phase: <phase>
- Complexity: TBD

## Environment (Phase 0 probe)
- Sources: tracker <jira|linear|github|gitlab|none> · wiki <confluence|notion|repo docs|none> · design <figma|none> · code host <gh|glab|none> · monitoring <sentry|crashlytics|none> · device <mobile-mcp|none>
- Enabled plugins: <list>
- Stack: <stack> | unknown
- Pipeline profile: <plugin>:<skill> | none — <reason>

## Agent bindings
(role → agent | inline — reason)

## Checklist
- [ ] debug               (root cause + reproduction in debug.md)
- [ ] confirmation-gate
- [ ] contract            (acceptance.json frozen and committed)
- [ ] regression-test-red (failing test reproduces the bug)
- [ ] fix-green           (test passes, suite green once)
- [ ] quality             (finalize PASS)
- [ ] acceptance          (v1rus-accept finish)
- [ ] report

## Test loop log
## Notes
```

After every phase: tick the item and append `<!-- CHECKPOINT: <phase> DONE @ <ISO-date> -->` to the
artifact (disk only). Three milestone commits: `[<slug>] debug: <summary>` → `[<slug>] fix:
<summary>` → `[<slug>] docs: bug-fix report`. Subagents never commit. Never `--no-verify`, never force;
the branch is pushed once, after the report commit, or with the blocked report.

## Phase 2 — Reproduce and locate the root cause (main session)

Run *Recon* from the `feature-pipeline` skill first; for a bug the monitoring class (stack traces,
frequency, affected versions), duplicate tracker issues and recent PRs on the area matter most. Find
the offending code with `ast-index`, and `v1rus-core:explorer` for broad multi-file searches. Do
not edit product code here. Questions follow the *Tier and questions* section of the
`feature-pipeline` skill: whatever you cannot determine from code, logs and the ticket (exact trigger
steps, observed vs expected, environment, edge cases the fix must cover) goes into the opening
interview defined there, run after the gap-check below; everything else becomes an `ASSUMPTION:` in
`debug.md`, closed by the assumption check.

Write `debug.md`:
- **Reproduction steps** — ordered, deterministic.
- **Observed vs expected.**
- **Root cause** — the code path with `file:line`, and why it misbehaves.
- **Acceptance criteria** — `- **AC-1** — <observable behaviour>`: AC-1 is always the bug itself; then whatever else the report asks for.
- **Affected modules** and the **proposed fix** (one paragraph).
- **Regression test target** — location per the stack profile, the project command that runs it,
  and the **red assertion**: what is compared, the value expected and the wrong value the bug gives today.

**Gap-check:** spawn `v1rus-core:expert-reviewer` with `lens: product` and `debug.md`: is the expected
behaviour fully specified, which related edge cases the test should cover, is the fix too narrow or
too broad, what "fixed" means. Fold the answers into `debug.md`; what still blocks goes into the single
opening interview. If the agent is unavailable, do it yourself.

Checkpoint, tick `debug`, commit `[<slug>] debug: root cause + repro`.

## Phase 3 — Confirmation gate

Summarise the root cause and fix, name the size (charter) and give a complexity score (1–10, `v1rus-workflow` bands). Pause with
`AskUserQuestion` — **Approve** (record `Complexity: N`) or **Revise** (rework `debug.md`, return here) —
only when a stop condition from the `feature-pipeline` skill holds (one-way door, goal ambiguity, anomaly).
Otherwise record `Complexity: N` and log `Confirmation: auto (complexity N) — <why it is safe>` in Notes.

A no-device unit or integration test that reproduces the bug makes the failing test **mandatory**.
Only a bug unreachable without a device gets a tracked exception in Notes (with an issue reference);
then skip Phase 4. Never skip the test silently. Tick `confirmation-gate`.

**Contract.** Follow stages 1–3 of the `v1rus-core:acceptance` skill now, before any product code: flow `light` up to complexity 6
without a risk flag, else `full`. The check of the bug's criterion is the regression test, with a `red` proof; the test file does not exist
yet, so `{"mode": "pending"}` is right here and Phase 5 fills it. Commit it with `debug.md`; tick `contract`. In the `full` flow start the acceptor (stage 4) once Phase 5 has
filled the red proof, beside the first `reviewer` of Phase 6.

## Phase 4 — Red — `test-writer`

Spawn `v1rus-core:test-writer` (stack + profile) with `debug.md`: one regression test asserting the
**expected** behaviour, in the location `debug.md` names. Then run the bound test agent
(`v1rus-core:verifier` unless the profile names another) on that test scope and ask it for the test's name, that
it ran, and its failure message verbatim. Red counts only when all three hold:

- the regression test itself **ran** (not zero tests, not skipped, not another test);
- it **failed on the red assertion** of `debug.md`, with the wrong value recorded there;
- nothing else explains the failure: a compile error, a missing dependency, a broken fixture, a timeout or an
  environment error is **not red**.

It does not compile because the fix adds a symbol → `v1rus-core:implementer` first adds a signature-only stub (no
behaviour, returning what the code gives today), then run again. It passes → the test misses the bug: send
`test-writer` back with the gap. It fails for another reason → fix the test or the environment, or correct
`debug.md` when the root cause was wrong; never accept the failure as it is. Write the command, the test's name
and the failing assertion line into `debug.md` under *Red proof*, then tick `regression-test-red` — no commit; the
test lands with the fix.

## Phase 5 — Green — `implementer` ⇄ test agent

Spawn `v1rus-core:implementer` in fix mode (stack + profile, `debug.md`, the failing test, the
profile's finalizer checklist): fix only the root cause, minimal diff. Then loop:
1. Test agent runs the bug's test (the one of *Red proof*, unchanged) and, once it is green, the whole suite once → `test-results-<n>.md`, PASS or FAIL.
2. PASS → tick `fix-green`.
3. FAIL → log the iteration, re-spawn `implementer` with the exact failures, repeat with only what failed (*When tests run*, `v1rus-workflow` skill).

Three iterations in a row without a new failure fixed → blocked: report the failing output and what was
tried. Leave without green otherwise only on a stop condition: ask, record in Notes.

Fill the pending `red` proof by an amendment (reason `planned`): the command, the test file as overlay, and a distinctive part of the failing
line of *Red proof* as `match` (a regular expression: escape `( ) [ ] . * +`, or leave them out).

**→ Milestone `fix`:** commit the production change, the regression test and `acceptance.json` as `[<slug>] fix: <bug
summary>`. Later fixes are amended into it.

## Phase 6 — Quality — `finalize` skill

Invoke the `finalize` skill with the slug and `debug.md` as the context artifact. In the same message as its first `reviewer` start the
acceptors that `v1rus-accept searches <slug>` names (stage 6 of the `acceptance` skill). Its fixes are
amended into the `fix` commit; after them run the bug's test and the tests they can affect once, not the whole suite again. ESCALATE → show the unresolved
findings after one more fix round, then ask: continue, back to the fix, or accept with the risk in Notes.
Tick `quality`.

## Phase 7 — Acceptance and report → Milestone `docs: report`

Follow stages 7–9 of the `v1rus-core:acceptance` skill: the script proves the checks and the red proof on the committed code and runs
the scenarios of the search, an independent acceptor judges. Not accepted → back to Phase 5 with the reasons.
Put the root cause and the fix in one or two sentences into `narrative.json`; the script writes `REPORT.md`, never you. Tick
`acceptance` and `report`, commit `REPORT.md`, `acceptance.json`, `narrative.json`, `STATE.md`, `debug.md`, `test-results-*` and the finalize receipts (staged by name; agent memory stays
local) as `[<slug>] docs: bug-fix report`. Push the branch (`git push -u origin <branch>`, no PR unless asked) and
close with the final message the `acceptance` skill describes.

## Resume

Continue from the first unchecked item, reusing artifacts; mid-loop → from the last
`test-results-<n>.md`.
