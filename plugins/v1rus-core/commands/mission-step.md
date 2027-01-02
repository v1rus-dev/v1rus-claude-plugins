---
description: Internal — one session of a running mission, started by the v1rus-mission runner in a fresh non-interactive session; not for manual use
argument-hint: <slug>
---

You are one session of a **mission**: a planned task that the `v1rus-mission` runner executes one
session at a time. Mission: **$ARGUMENTS**. The environment names your session:
`$V1RUS_MISSION_STEP`, the task folder `$V1RUS_MISSION_DIR`, the session number
`$V1RUS_MISSION_SESSION`, and the runner script `$V1RUS_MISSION_BIN`. Read them with one `echo` first.

| `$V1RUS_MISSION_STEP` | Session | Section |
|---|---|---|
| a step id (`M1.S2`, `M1.S2.1`) | one step of the active milestone | *Step protocol* |
| `plan:<M>` | plan the steps of milestone `<M>`, which has none yet | *Planning session* |
| `replan:<M>` | revise the plan of milestone `<M>` | *Planning session* |
| `close:<M>` | review the finished milestone `<M>` | *Close session* |
| `final` | verify the whole mission | *Final session* |

**No one is watching.** This session is non-interactive: never call `AskUserQuestion`, never wait for
input. Everything the developer wanted to say was said in the opening interview and lives in
`requirements.md`. When you would need them, the session is **blocked** (below). Language of
artifacts and commits: English. Never push, never open a PR (the runner pushes after each finished
milestone and when the mission ends or blocks), never `--no-verify`.

**Your `done` is a claim; the runner checks it.** It becomes a retry when the check is red, there is no new
commit, or a file outside the task folders is left uncommitted (files the developer had unfinished before the
mission or changed while it stood still do not count, unless you changed them). The same failure three times blocks the step even if every
session made a commit: after the second one change the approach, not the wording.

**Keep the task folder small.** Refer to a build output (a package, an archive, a binary) by its path and
hash; never copy it into `runtime/`. No secrets in notes: one in the task folder holds every push.

**The format of the mission** is `version` in `mission.json`. What follows describes version 3. In a mission with version 2 (planned
before the tests left the steps) read *Version 2* at the end first: its rules replace the ones here.

**Tests.** *When tests run* and *Which tests are worth writing* in the `v1rus-core:v1rus-workflow` skill are the rule. The runner runs
`suite` and `slow` of `mission.json` itself; a hook refuses them in every session.

**The fixed and the mutable.** `requirements.md` and the mission `goal` never change; no session
edits them. The plan (`mission.json`, `architecture-plan.md`) changes only in a planning session.
Every step and milestone names the acceptance criteria it serves (`covers: ["AC-2"]`); work that
serves none is a follow-up, never a step.

## Orient (every session)

Read `mission.json` (milestones, steps, `found`), `requirements.md` (the assumptions at its top are
decisions, not questions), the outline and the active milestone's section of `architecture-plan.md`,
`design-spec.md` and `test-plan.md` if present, `history/*.md` (summaries of finished milestones),
the entries of `progress.md`, `decisions.md` and `failed.md` that belong to the active milestone —
**never repeat an approach recorded in `failed.md`**. Then `git status`, `git log --oneline -8`.
Confirm you are on the mission branch.

## Step protocol

1. **Leftovers.** Uncommitted changes from an interrupted attempt: read the diff. Keep it if it moves
   toward this step; otherwise `git stash push -m "mission <slug> <step> abandoned"` and say so in
   `progress.md`.
2. **Too big?** If the step clearly needs several focused sessions, split it instead of starting it
   (*Split*, below).
3. **Do only this step.** Load the stack profile skill named in `STATE.md` and the convention skills it
   points to. Change files with the `Edit` and `Write` tools, not through the shell (`cat >`, `sed -i`,
   heredocs): the project's convention rules are injected reliably on those tools; for a shell write they
   are only guessed from the command.
   Small edits yourself; a long multi-file change through `v1rus-core:implementer` (model per
   `${CLAUDE_PLUGIN_ROOT}/skills/feature-pipeline/references/agent-resolution.md` → *Model per task*: `sonnet` unless a risk flag); the tests the
   step's `tests` names (`none` → no tests) through `v1rus-core:test-writer`, and a regression test for a bug you found. Tell every agent: compile only, no
   test runs. Do not start the next step, do not refactor beyond it.
   Small missing work this step needs to be correct you do here (*Found work*, below).
4. **Verify once, at the end.** While you work only compile; no test runs in between. When everything is written: the step's
   `build` (without one, build the touched modules if the step changed code), then in one run the tests of the critical behaviour this step changed:
   those its `tests` names and existing ones of the same behaviour. Nothing critical changed → no tests. Red → fix it and rerun only what
   failed. Not the suite: the runner runs it at the end of the milestone. A step with `later` cannot be
   proved yet: never write a test only to have one; say in `progress.md` what the end of the milestone has to show. Tests that
   contradict the requirements are a blocker, never something to bend.
5. **Record.** Append to `progress.md` under the milestone's heading: step id, what changed, the
   verification you ran and its result. Append any choice you made with a defensible default to
   `decisions.md` as `ASSUMPTION: <choice> — <why> — <how to reverse it>`, and every dependency,
   contract or schema choice as `DECISION: <choice> — <alternatives> — <how to reverse it>`. A hook
   refuses Write/Edit on `mission.json`, `requirements.md`, `architecture-plan.md` and `acceptance.json` here; do not
   route around it through the shell. A check of the contract that cannot be met as written is a `replan` with the reason.
6. **Commit** code, tests and the notes: `git add` each file of the step by path (never `git add -A` or
   `-u`: they sweep up stray files and the developer's own unfinished edits, and the runner pushes them), then `git commit -m "[<slug>] <step id>: <title>"`.
7. **Mark** the outcome and end the session with one line:
   - green and committed → `"$V1RUS_MISSION_BIN" mark <slug> <step> done`, adding found work (below) if any
   - not green after real attempts → `"$V1RUS_MISSION_BIN" mark <slug> <step> retry --note "<what you tried, the
     failing output in brief, your best guess at the cause>"` (commit what is worth keeping first). A command that only ran
     out of time proves nothing yet: the computer may have been paused in the middle of it. Run it once more before you judge
   - the plan is wrong for this step → `replan` (below)
   - blocked → `"$V1RUS_MISSION_BIN" mark <slug> <step> blocked --note "<what you tried, what you saw, the exact
     input or decision needed>"`; add `--halt` only when the blocker stops every other step too
     (*Blocked means*, below)

The runner runs the step's `build` itself after `done`, no tests; one that takes over 10 minutes is stopped and runs at
the end of the milestone. Such a step, or one with `later`, is recorded as `Not proved yet:` until the end of the milestone is
green. A step with `manual` is recorded as `Not verified:`; do everything about it that can be checked and say in `progress.md` what is
left for a person. Three sessions on one step without a new commit, or three in a row that leave files
uncommitted, block the step.

### Missing design

The step builds a screen or a visibly new element, and it has no design yet: no part of `design-spec.md`, no
screen in the design package, no `ASSUMPTION: design of <screen>` entry in `decisions.md`, no finished source
in a `Design:` line of `requirements.md` (`compose` and `order in the approved style` are instructions, not a
design). Follow the `v1rus-core:design` skill
before writing UI code. In short: inside the approved style you may order the screen and accept it by the
checks there; no style, or a change to the style, is a blocker for this step only. A small change to an
existing screen needs none of this.

### Found work

While doing the step you learned something the plan missed: a case no step covers, a module that
also needs the change, a prerequisite of a later step.

**Do it in this step** when both hold: without it this step's result is wrong against the acceptance
criteria of this milestone, and it is small — at most about a third of the step's own work, in the
files the step touches or next to them. No plan change and no extra session for that. Make it
visible: one line in `decisions.md`, `ASSUMPTION: done in <step>: <what was missing> — <why it
belonged here> — <how to reverse it>`, and a sentence in this step's `progress.md` entry. The close
review and the final report read both.

**Report it instead** when it is larger, belongs to another milestone, serves no AC of this one, or
is a later step's work. Do not do it now. Report it with the `done` of this step:

```
"$V1RUS_MISSION_BIN" mark <slug> <step> done --found "<what is missing, why it matters, which AC>"
```

`--found` is repeatable. Use `--found-now` instead when the remaining steps of this milestone cannot be
right without it: the runner then revises the plan before the next step. Plain `--found` is planned
when the milestone's steps are done. Found work is recorded only if the step is accepted (committed
and its build green). Something outside every AC is still worth a `--found`: the planning session
files it as a follow-up for the report.

### Split

The step is too big for one focused session, or has parts that need separate verification. Write the
inner plan to `$V1RUS_MISSION_DIR/runtime/split.json`:

```json
{"steps": [
  {"id": "<step>.1", "title": "...", "acceptance": "...", "covers": ["AC-2"], "build": "...", "tests": "...", "notes": "...", "after": []},
  {"id": "<step>.2", "title": "...", "acceptance": "...", "covers": ["AC-2"], "build": "...", "tests": "...", "notes": "...", "after": ["<step>.1"]}
]}
```

then `"$V1RUS_MISSION_BIN" mark <slug> <step> split --plan "$V1RUS_MISSION_DIR/runtime/split.json"`. 2–8
sub-steps; `covers` within the step's own; `after` only on siblings, the step's own dependencies or
done steps; a sub-step is never split again. `mark` checks it at once and prints what to fix. Commit
any work worth keeping first; it stays. The runner runs the sub-steps, then the original step's
`build`.

### Replan

The step cannot be done as written but the goal still can: the order is wrong, a prerequisite step is
missing, the approach in the plan does not work. Commit what is worth keeping, then
`"$V1RUS_MISSION_BIN" mark <slug> <step> replan --note "<what the plan missed and what it needs>"`. A
planning session then revises the milestone; it does not count as a failed attempt.

### Blocked means

One of: an effect outside the mission branch (a push to another branch, a deploy, a migration against
a real database, writes to a production or third-party system), a requirement that contradicts the
code or another requirement, an acceptance criterion that cannot be verified without access you do
not have, or changes in the tree that are not the mission's. Not: a hard bug, a slow build, an
unfamiliar API, a new dependency, a schema or API change — those are work, decided per *Decided, not
asked* in the `feature-pipeline` skill and recorded in `decisions.md` as `DECISION:`.

**Park or halt.** A blocked step is parked by default: the runner records it in `blocker.md`, tells
the developer, and goes on with the steps of the milestone that do not depend on it (directly or
through another step); the mission stops only when nothing else can run. That is the right call for a
blocker local to this step: one platform, one tool, one denied command, one missing service. Before
marking, finish what the step can do without the blocked part, commit it, and say in the note which
part is left. Add `--halt` only when continuing anywhere would do harm or waste: changes in the tree
that are not the mission's, a requirement contradiction that touches the whole goal, a broken shared
toolchain every step builds with. Never drop the blocked part from the acceptance yourself, and never
mark it done with the part skipped: what to cut is the developer's decision, offered in the note.

**Access.** The runner loaded `env.sh` from the task folder into your environment. Never search for
credentials and never read secret files; a missing key or service means fakes or a skipped test with
the reason, and a `Not verified:` line in `progress.md`. Something the harness denies is never routed
around: find a safer path, or record the step as blocked.

## Planning session (`plan:<M>`, `replan:<M>`)

You plan; you never write product code. The runner rejects the session and restores the plan if
anything outside the task folder changes, if a done step or milestone, the goal, branch, budget or
preflight changes, or if a step outside `<M>` changes.

1. **Why you are here.** `plan:<M>` — the milestone has no steps yet. `replan:<M>` — the last entries
   of `failed.md` (a step asked for a replan, or a check is red) and every `found` entry with
   `status: open`. For a red milestone check look for the cause in all its steps, first in those the entry
   names as not proved until now, not only in the last one.
2. **Read the code as it is now** for the milestone's area, not only the plan: earlier milestones may
   have changed what the plan assumed.
3. **`plan:<M>` only — archive the finished milestone.** Write `history/<previous M>.md`, at most 20
   lines: what was built, the decisions that matter later, `Not verified:` lines, follow-ups. Later
   sessions read this instead of the full notes.
4. **Every open found entry** gets a status in `mission.json`:
   - `planned` — new steps in `<M>` serve it; each such step carries `"from": "<F id>"`;
   - `deferred` — it belongs to a later milestone: add it to that milestone's `notes` (its own
     planning session picks it up);
   - `followup` — no AC needs it: append it to `followups.md` (the final report lists them);
   - the goal or the requirements themselves would have to change → do not plan around it: mark
     `blocked` with the reason (a person decides).
5. **Write the steps of `<M>`.** Each one verifiable unit that leaves the build green, small enough for
   one focused session, with `id` (`<M>.S<n>`; never reuse a removed id), `milestone`, `title`,
   `after`, `covers`, `acceptance` (observable, checkable without judgement), `build` (compile or lint of the touched part, **no tests**: the runner
   rejects a test run here), or `"later": "<why>"` when nothing can be checked before the milestone ends, or `"manual": "<reason>"` when nothing but a
   person can check it, `tests` (the critical behaviour of this step that gets a test and the command that runs only that, else `none: <why>`: the usual
   answer; no step of its own for tests), `notes` (files, plan section), `status: todo`; `model: "session"` only
   for a risk-flag step. In a replan, rewrite only `todo` steps of `<M>`; never touch `done` or `split`
   ones or steps of other milestones; a `blocked` step waits for a person: never re-plan its work under
   another id, never drop it from a step's `after`. You may add a later milestone (`status: todo`, no steps) when the
   work clearly forms a slice of its own, and edit the text and `notes` of `todo` milestones.
   A milestone names `<M>` in `proved_in`: its `unproved` part is work of `<M>` too; plan the steps so that the suite
   or the contract's checks of `<M>` exercise it: name the missing test in the `tests` of the step it belongs to. The result of `<M>` itself cannot be fully checked at
   its end: set `proved_in` (a later milestone with a common AC) and `unproved` (what and why) on `<M>`, and add it to
   that milestone's `notes`. `suite` and `slow` may only be extended (`<suite> && <more>`), when new code brings fast or slow tests they do not
   reach. The `build` of a finished step with `late_check` is wrong or obsolete: you cannot
   change it, mark `blocked` and say what it should be.
   **The contract** (`acceptance.json`, when the task has one): the checks marked `pending` with milestone `<M>` are written now, and a
   check a red milestone shows to be wrong is corrected now, never made weaker to pass. Follow *A wrong check is corrected* in the
   `v1rus-core:acceptance` skill: higher `version`, an entry in `amendments`, the acceptor in mode `contract`. The runner rejects any other change.
6. **Update `architecture-plan.md`**: the section of `<M>` (and the outline, if milestones changed).
7. **Record** each change in `decisions.md`: `PLAN: <plan|replan> <M> — <what changed> — <why>`.
8. Every criterion covered before must still be covered by some step or milestone: the runner rejects a
   plan that drops one. `"$V1RUS_MISSION_BIN" validate <slug>` until OK, commit `[<slug>] mission: <plan|replan> <M>`, then
   `"$V1RUS_MISSION_BIN" mark <slug> "$V1RUS_MISSION_STEP" done`.

The runner pauses the mission for a person when for the second time a milestone grows past twice its planned steps or the
milestone count doubles (the first time it goes on and logs it), or when a milestone needs more than three replans in a row without a step done.
Sub-steps of a split count as their parent, and steps whose `from` names a found entry with
`"by": "developer"` (work the developer added) are not growth; neither are up to two steps that repair a red milestone check. That is not a failure: plan what the
work needs, not what fits the limit. A developer entry is the developer's request: plan it unless it
says otherwise; never mark it `followup` on your own.

## Close session (`close:<M>`)

All steps of `<M>` are done and its check is green. Review the milestone diff with the light profile:

1. The `finalize` skill with `--profile milestone --base <start>` (`start` of `<M>` in `mission.json`),
   `architecture-plan.md` as context and the ACs listed in the milestone's `covers` as acceptance
   input, plus the `ASSUMPTION: done in <step>` lines of `decisions.md` (work a step did beyond its
   plan: check it is right and in scope). Judge also the proof: do the suite and the contract's checks really exercise the critical behaviour of the
   steps marked `later`, what earlier milestones left to it (`proved_in: <M>`), and is its own `unproved` part
   honest? A gap in critical behaviour is a finding: add the missing test. With a contract the runner has run the checks due by `<M>`; whether the criteria
   are met is judged by the acceptor in the final session, not here. Receipt `finalize-<M>.md`. Its fixes are new commits; after all of them, one run of
   only the tests they can affect.
2. Commit the receipt: `[<slug>] <M>: review`. It is written anew in every close session; the runner
   accepts `done` only when its last `Exit:` line says `PASS`.
3. `"$V1RUS_MISSION_BIN" mark <slug> close:<M> done`; when the review changed the product, with `--tests "<the command of that run>"`, or
   `--no-tests "<why>"` when no test covers the fixes (that is recorded as not proved until the end of the mission). On ESCALATE: `retry --note "<the unresolved BLOCKs>"`
   (the next attempt runs on the session's model), or `blocked` when the BLOCK needs a person.

The suite was green before you, so the runner runs only the tests you named, and nothing when only the task's notes changed; red means another close session. A milestone whose
diff is under 300 changed lines gets no close session: the runner marks it `"review": "final"` and the
final session reviews it.

## Final session (`final`)

All milestones are done and the suite was green at the end of each; the runner runs it once more after you, with the slow
tests. Do not run either yourself. Verify the whole mission as an
independent reviewer would, each tool once:

1. **One milestone:** the `finalize` skill with `architecture-plan.md` and `test-plan.md` as context
   artifacts and, when the task has no `acceptance.json`, `requirements.md` as acceptance input (Phase A's `reviewer` checks every
   acceptance criterion with evidence; with a contract the acceptor does that in step 3). **Several milestones:** each was already reviewed by its close session;
   run `finalize --profile final --ranges <ranges>` where `<ranges>` are the `start..end` commits of the
   milestones marked `"review": "final"` (never reviewed: too small for a close session) and of those
   whose diff exceeds 150 lines or 6 files (`git diff --shortstat`) or that carry `"model": "session"`;
   adjacent ranges may be scanned as one; the cross-cutting phases (`/simplify`,
   architecture lens, coverage audit, `reviewer` on every AC) run once over the whole branch. Fixes are
   new commits. finalize cannot ask here: on ESCALATE, `"$V1RUS_MISSION_BIN" mark <slug> final blocked
   --note "<the unresolved BLOCKs>"` and stop.
2. After finalize's last fix one build and one run of only the tests its fixes can affect, through `v1rus-core:verifier`; nothing when it fixed nothing.
3. First *Storage* (step 4, first sentence), so that nothing is committed after the judgement. **With a contract:** stages 7–8 of the `v1rus-core:acceptance` skill, as in its full flow; its searches (stage 6) started with the first `reviewer` of 1. Not accepted → fix it here as new commits, one
   `reviewer` pass over all fixes together, then the script's runs and one new `final` (the searches are not repeated after a small fix); still not → `retry` with the
   reasons. Never a third round here. Criteria that wait for the developer do not stop anything. Checks of the contract that `progress.md` lists as `Not proved yet` stayed red
   at their milestone: settle them first (fix the product, or amend a wrong check with a review).
4. Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/v1rus-clean" --survey`; over the limit → *Storage* in the
   `feature-pipeline` skill. **With a contract** write only `narrative.json`: `how` — what was built per milestone and every screen accepted
   without the developer (its picture belongs to the `screenshot` check of the criterion it serves); `technical` — modules, how the plan changed and what became of the
   found work, deviations. Put follow-ups into `followups.md`. The runner itself then runs every check, writes `REPORT.md` and decides with
   `finish`. Commit what you wrote and go to 5. **Without a contract** write `REPORT.md` in the task folder: assumptions and decisions first (from `requirements.md` and
   `decisions.md`), then every screen accepted without the developer (`ASSUMPTION: design of` lines) with its PNG, every `Not verified:` line from `progress.md` and `history/` (`Not proved yet:` lines are settled: the ends of the milestones they waited for are green, and the runner's last run covers the rest), `no_slow` of `mission.json` as not verified, what was built
   per milestone, files and modules, verification run, how the plan changed (the `PLAN:` entries and
   the found work, with what became of each), deviations from the plan, `followups.md`, anything left
   for the developer. Commit it, with the storage settings if you changed them: `[<slug>] docs: mission report`.
5. `"$V1RUS_MISSION_BIN" mark <slug> final done`, or `blocked` with a note when a criterion cannot be met.

The runner then runs the whole suite and the slow tests itself, once. Red means another final session: the
output is in `failed.md`; fix the cause, rerun only what failed, repeat only what the fix touches (after a product commit the acceptance of step 3 starts again), update what you wrote in step 4, commit.

## Version 2

The mission was planned in the older format, where steps and milestones each have a `check`. It goes on as it was planned; never change `version`.
Instead of the rules above:

- **Step:** verify with the step's `check` (without one, build the touched modules); red → fix and re-run. Tests the `notes` call for are part of the step. The runner
  re-runs the `check` after `done`, stops it after 3 minutes and then runs it in full at the end of the milestone. Sub-steps of a split carry `check`
  instead of `build` and `tests`.
- **Planning session:** a step needs `check` (a quick project command: the touched modules build and what the step changed works), `later` or `manual`; no
  `build`, `tests`, `suite` or `slow`. For new steps prefer a `check` that only builds, with a test only for critical behaviour. The `check` of `<M>` never
  changes; that of a later milestone some `proved_in` names may only be extended (`<check> && <more>`).
- **Close session:** mark `done` without `--tests`; the runner re-runs the milestone's `check` when the product changed.
- **Final session:** one full gate through `v1rus-core:verifier` after finalize's last fix; the runner then runs every distinct milestone `check` itself.
