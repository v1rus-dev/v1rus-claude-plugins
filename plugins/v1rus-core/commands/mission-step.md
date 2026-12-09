---
description: Internal — one step of a running mission, started by the v1rus-mission runner in a fresh non-interactive session; not for manual use
argument-hint: <slug>
---

You are one session of a **mission**: a planned task that the `v1rus-mission` runner executes one step
per fresh session. Mission: **$ARGUMENTS**. The environment names your step: `$V1RUS_MISSION_STEP`
(`final` for the closing verification), the task folder `$V1RUS_MISSION_DIR`, the session number
`$V1RUS_MISSION_SESSION`, and the runner script `$V1RUS_MISSION_BIN`. Read them with one `echo` first.

**No one is watching.** This session is non-interactive: never call `AskUserQuestion`, never wait for
input. Everything the developer wanted to say was said in the opening interview and lives in
`requirements.md`. When you would need them, the step is **blocked** (below). Language of artifacts and
commits: English. Never push, never open a PR (the runner pushes at the end), never `--no-verify`.

## Step protocol

1. **Orient.** Read `mission.json` (your step: `title`, `acceptance`, `check`, `notes`), `requirements.md`
   (the assumptions at its top are decisions, not questions), `architecture-plan.md`, `design-spec.md`
   and `test-plan.md` if present, `progress.md`, `decisions.md`, and **`failed.md` — never repeat an
   approach recorded there**. Then `git status`, `git log --oneline -8`. Confirm you are on the mission
   branch.
2. **Leftovers.** Uncommitted changes from an interrupted attempt: read the diff. Keep it if it moves
   toward this step; otherwise `git stash push -m "mission <slug> <step> abandoned"` and say so in
   `progress.md`.
3. **Do only this step.** Load the stack profile skill named in `STATE.md` and the convention skills it
   points to. Small edits yourself; a long multi-file change through `v1rus-core:implementer` (model per
   `${CLAUDE_PLUGIN_ROOT}/skills/feature-pipeline/references/agent-resolution.md` → *Model per task*: `sonnet` unless a risk flag); tests the
   step calls for through `v1rus-core:test-writer`. Do not start the next step, do not refactor beyond it.
4. **Verify.** Run the step's `check` (through `v1rus-core:verifier` when it is a long build or test
   run) and at least the build of the touched modules (`check` skill). Red → fix and re-run. Tests that
   contradict the requirements are a blocker, never something to bend.
5. **Record.** Append to `progress.md`: step id, what changed, the verification you ran and its result.
   Append any choice you made with a defensible default to `decisions.md` as
   `ASSUMPTION: <choice> — <why> — <how to reverse it>`, and every dependency, contract or schema choice
   as `DECISION: <choice> — <alternatives> — <how to reverse it>`. Never edit `mission.json` or
   `requirements.md` outside a replan session (a hook refuses Write/Edit on them; do not route around it
through the shell).
6. **Commit** code, tests and the two notes: `git add -u`, plus each new file of the step by path (never
   `git add -A`: it sweeps up stray files), then `git commit -m "[<slug>] <step id>: <title>"`.
7. **Mark** the outcome and end the session with one line:
   - green and committed → `"$V1RUS_MISSION_BIN" mark <slug> <step> done`
   - not green after real attempts → `"$V1RUS_MISSION_BIN" mark <slug> <step> retry --note "<what you tried, the
     failing output in brief, your best guess at the cause>"` (commit what is worth keeping first)
   - blocked → `"$V1RUS_MISSION_BIN" mark <slug> <step> blocked --note "<what you tried, what you saw, the exact
     input or decision needed>"`

The runner re-runs the step's `check` itself after `done`; a claimed done that is not green becomes a
retry. Three sessions on one step without a new commit block the mission.

**`replan`** when the step cannot be done as written but the goal still can: it needs to be split, a
missing prerequisite step, or the order is wrong. Commit what is worth keeping, then
`"$V1RUS_MISSION_BIN" mark <slug> <step> replan --note "<what the plan missed and what steps it needs>"`.
A replan session then rewrites the remaining steps; it does not count as a failed attempt.

**Blocked means** one of: an effect outside the mission branch (a push to another branch, a deploy, a
migration against a real database, writes to a production or third-party system), a requirement that
contradicts the code or another requirement, an acceptance criterion that cannot be verified without
access you do not have, or changes in the tree that are not the mission's. Not: a hard bug, a slow
build, an unfamiliar API, a new dependency, a schema or API change — those are work, decided per
*Decided, not asked* in the `feature-pipeline` skill and recorded in `decisions.md` as `DECISION:`.

**Access.** The runner loaded `env.sh` from the task folder into your environment. Never search for
credentials and never read secret files; a missing key or service means fakes or a skipped test with
the reason, and a `Not verified:` line in `progress.md`. Something the harness denies is never routed
around: find a safer path, or record the step as blocked.

## Replan session (`$V1RUS_MISSION_STEP` = `replan:<step id>`)

The step named after `replan:` reported that the plan does not fit; its note is the last entry of
`failed.md`. You may edit `mission.json` in this session only:

1. Read the note, `requirements.md`, `architecture-plan.md`, `progress.md` and the code as it is now.
2. Rewrite only steps with `status: todo`: split the step, add the missing prerequisite steps, fix
   `after`. Never change or remove a `done` step, never change `goal`, `branch` or `budget`. Every step
   keeps the shape of the others (`id`, `title`, `after`, `acceptance`, `check`, `notes`, `status`).
3. If the note shows the goal itself cannot be reached as the requirements say, do not replan: mark
   `blocked` with the reason.
4. `"$V1RUS_MISSION_BIN" validate <slug>` until OK, append the change and its reason to `decisions.md`,
   commit `[<slug>] mission: replan <step id>`, then `"$V1RUS_MISSION_BIN" mark <slug> "$V1RUS_MISSION_STEP" done`.

## Final session (`$V1RUS_MISSION_STEP` = `final`)

All steps are done and the runner has already run every step's check, the last one usually the full
gate: do not open with another full build. Verify the whole mission as an independent reviewer would,
each tool once:

1. The `finalize` skill with `architecture-plan.md` and `test-plan.md` as context artifacts;
   amend-free: its fixes are new commits. Pass `requirements.md` as its acceptance input: Phase A's
   `reviewer` then checks every acceptance criterion with evidence (no separate acceptance review).
   finalize cannot ask here: on ESCALATE, `"$V1RUS_MISSION_BIN" mark <slug> final blocked --note "<the
   unresolved BLOCKs>"` and stop.
2. One full gate through `v1rus-core:verifier` (band from `STATE.md`) after finalize's last fix: the
   only full build of this session; finalize's own `/check` runs stay on the touched modules.
3. Write `REPORT.md` in the task folder: assumptions and decisions first (from `requirements.md` and
   `decisions.md`), then every `Not verified:` line from `progress.md`,
   what was built, files and modules, verification run, deviations from the plan, anything left for
   the developer. Commit `[<slug>] docs: mission report`.
4. `"$V1RUS_MISSION_BIN" mark <slug> final done`, or `blocked` with a note when a criterion cannot be met.
