---
type: spec
slug: acceptance-and-reports
date: 2026-12-23
status: approved
platform: [cli, generic]
surfaces: [cli, background-job]
risk_areas: [agent-trust, secret-exposure]
non_functional:
  sla: "T1 adds at most two acceptor calls per round; added time is measured (AC-34)"
  a11y:
acceptance_criteria_ids: [AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-8, AC-9, AC-10, AC-11, AC-12, AC-13, AC-14, AC-15, AC-16, AC-17, AC-18, AC-19, AC-20, AC-21, AC-22, AC-23, AC-24, AC-25, AC-26, AC-27, AC-28, AC-29, AC-30, AC-31, AC-32, AC-33, AC-34, AC-35, AC-36, AC-37, AC-38, AC-39, AC-40, AC-41]
---

# Spec: Independent acceptance and human-readable reports

Date: 2026-12-23
Status: approved
Slug: acceptance-and-reports

---

## Context and Motivation

An agent's statement that its work is done is not evidence. Agents finish too early, overrate their own
work and sometimes change the tests instead of the code. Today only the mission runner re-executes
anything; `/feature` (T1, T2) and `/bugfix` rely on what the agents write about themselves, and even a
mission is pushed after its final session without a last check. The developer also gets no readable
result unless they ask for one.

This spec adds to `v1rus-core`: acceptance that does not depend on the author's word, a check of what the
change could have broken nearby, and a report a person can read in a minute. The rules are
stack-agnostic: v1rus defines contracts, verdicts and what counts as finished; the project supplies commands.

**Two barriers, both required.** A script proves that a check really ran against the committed code. An
independent reviewer judges whether that check proves the criterion. A green build says nothing about a
double tap, and a reviewer cannot tell whether tests were really run.

**What this does not promise.** The agent, the script and the evidence share one OS user. The design
catches overconfidence, shortcuts and forgetting, not deliberate forgery; only a re-run where the agent
cannot write (CI) does that. The documentation must say so.

## Terms

| Term | Meaning |
|---|---|
| Task folder | `.claude/tasks/<slug>/`, committed |
| Report home | `<main checkout>/.claude/reports/<slug>/`, never committed, shared by all worktrees |
| Contract | `acceptance.json` in the task folder: how each criterion is proved |
| Planning paths | the task folder, the design package and `.claude/acceptance.config.json` |
| Product files | everything else that is tracked, or untracked and not ignored |
| Author | whoever plans, writes or fixes the change: orchestrator, planner, implementer, step session |
| Acceptor | the new `v1rus-core:acceptor` agent, always started in a fresh context |
| Base | commit where the task started, stored in the contract by `init`; see *Base* for merges |
| Subject | the identity of what was accepted: tree of the commit without the task folder, contract blob, hashes of the disposable files the contract lists. Settings are part of the tree. Files of nearby scenarios are hashed with the nearby run and checked separately |

## Acceptance Criteria

### Phase 1: close the holes in what exists

- [ ] **AC-1** — After a final mission session marks `done`, the runner itself runs every distinct milestone
  `check` before it records the mission as done. A red one goes to `failed.md` and starts another final
  session, limited by `attempts_per_step`; the mission does not count as done.
- [ ] **AC-2** — `validate` rejects a step with none of `check`, `later: "<why nothing can check it yet>"` and
  `manual: "<why only a person can>"`. A mission that already has `runtime/runner.json` gets a warning instead.
- [ ] **AC-3** — A step, close or final `done` becomes `retry` while the tree has uncommitted product files that
  are new or changed since the mission started. Files that were dirty at the start with the same content, and
  files the developer changed while the mission stood still, are ignored. Three such refusals in a row block the
  step. What a blocked step leaves uncommitted goes to a named stash, so that independent steps start clean.
- [ ] **AC-4** — A close session marked `done` is refused when its `finalize-<M>.md` is missing or does not say
  `Exit: PASS`.
- [ ] **AC-5** — A planning session is rejected when a criterion covered by a step or milestone before it is
  covered by none after it.
- [ ] **AC-6** — The same failure signature three times on one step or milestone blocks it, even if every session
  made a commit.
- [ ] **AC-7** — `/bugfix` accepts the red phase only when the regression test ran and failed on the assertion
  recorded in `debug.md`. A compile or environment error does not count; a signature-only stub without
  behaviour may be added first so that the test compiles.

- [ ] **AC-37** — The runner pushes the mission branch after every finished and verified milestone, before the next one
  starts, and when the mission ends or blocks. It does not push after single steps. A
  failed push does not stop the mission: it is logged and tried again at the next point.
- [ ] **AC-38** — v1rus removes its own old heavy files without being asked (see *Storage and cleanup*). It never touches
  committed files, open or blocked tasks, items waiting for the developer, or anything outside its own
  folders and the project's recorded list of rebuildable outputs.

- [ ] **AC-39** — A step's check is quick and shows only that nothing is broken; the milestone's check proves its steps
  together. A step check running over 3 minutes is stopped, is not a failure and runs in full with the milestone's
  check; the milestone cannot finish while it is red.
- [ ] **AC-40** — A milestone that cannot be fully checked yet names what is open (`unproved`) and the later milestone that
  proves it (`proved_in`, with a common criterion). A plan without that milestone is rejected, so nothing is left deferred
  when the mission is done.
- [ ] **AC-41** — The milestone's check is not repeated after a review that changed nothing but the task's notes. After the
  final session every milestone's check always runs again.

### Phase 2: acceptance

- [ ] **AC-8** — Every T1–T3 `/feature` task and every `/bugfix` has a committed contract before product code
  changes. `freeze` refuses when product files differ from the base, when the criterion ids differ from the
  requirements, or when a required contract review is missing or negative.
- [ ] **AC-9** — `run` executes checks in a clean copy of the commit and records command, exit code, duration, log
  and subject. Files that exist only in the author's working tree cannot influence the result.
- [ ] **AC-10** — A command that exits 0 without satisfying its `expect` (for example, no tests ran) is `error`,
  never `pass`.
- [ ] **AC-11** — A changed contract is accepted only with a higher `version`, an `amendments` entry with the
  reason and an acceptor review of exactly that contract blob. The report shows the first and current form of
  every changed check.
- [ ] **AC-12** — For a bug fix the script shows the regression test failing without the fix with the expected
  message and passing with it; both logs are kept.
- [ ] **AC-13** — Deleted tests, new skip markers, fewer assertions and changed snapshots, fixtures, build files,
  `env.sh` or acceptance settings are listed by the script. The acceptor judges each; an unjustified one makes
  the result FAIL.
- [ ] **AC-14** — A check that failed and then passed for the same subject is `not_proved (flaky)`. An
  amendment clears that only when it changes the command or its disposable files; the earlier attempts stay in the report.
- [ ] **AC-15** — The acceptor can lower a verdict and never raise one; it only confirms or refuses an obstacle the
  contract names, and the age of a nearby problem. Every judgement cites a command it ran or a
  `file:line`; the script rejects a judgement without either.
- [ ] **AC-16** — `v1rus-accept record` works only when called by the acceptor agent. If that agent cannot run, the
  task is blocked; the author never reviews itself instead.
- [ ] **AC-17** — A task counts as finished only when `v1rus-accept finish` succeeds for the current commit. Pushing is never
  blocked by acceptance: an unfinished task may be pushed, and its status everywhere says that it is not finished.
- [ ] **AC-18** — The mission runner re-executes the command checks itself after the final session; a worse result
  keeps the mission unfinished.
- [ ] **AC-19** — Below complexity 7 no permanent tests are required. A behavioural criterion is proved by a
  disposable check; a build, lint or text search is never accepted as its proof.
- [ ] **AC-20** — A task with anything not proved is not finished. It is finished as "waiting for you" when every open item
  waits for a person or has an outside obstacle that the acceptor confirmed.
- [ ] **AC-21** — The developer can accept, reject or knowingly accept the risk of an open item. The answer is tied
  to the subject, shown as theirs, and updates the reports. An agent cannot answer on its own.
- [ ] **AC-22** — No commands from a settings file, `env.sh` or a contract written by someone else run until the
  developer approves them on this machine.
- [ ] **AC-23** — Known secret patterns do not reach committed files, reports or publications: values are redacted,
  and `freeze`, `report` and `finish` refuse a task folder that contains one, naming file and line but not the value.

### Phase 2: nearby check

- [ ] **AC-24** — Every T1–T3 task and bug fix has a list of nearby scenarios made by the acceptor from the real
  diff, each with a concrete link to the change, or a stated reason why there are none. A second acceptor call looks only for
  non-obvious breakage and may honestly find nothing.
- [ ] **AC-25** — The script executes the scenarios. One that fails on the result and passes on the base is a
  regression and makes the result FAIL; one that fails on both is reported as pre-existing and not fixed
  silently. A scenario that could not be checked is shown and prevents PASS.

### Phase 3: reports

AC-26 and AC-27 already hold for `REPORT.md` in Phase 2; the HTML pages arrive in Phase 3.

- [ ] **AC-26** — Every T1–T3 task and bug fix ends with `REPORT.html` and `REPORT.md`, and the final message links
  to the HTML. A blocked task gets one too, from any stage: what is done, the last failure, what was tried,
  one question. Without a report for the subject the task is not finished.
- [ ] **AC-27** — Verdicts, commands, counts, pictures, test changes, assumptions and decisions come from the script.
  Headline, summary and tester steps come from the acceptor. Text by the author is marked and cannot change a
  verdict.
- [ ] **AC-28** — At 1280×800, without scrolling, the report shows the headline (one sentence), the summary (at most
  three), the verdict with counts and the start of "what is needed from you". Everything not verified is
  visible without opening a collapsed section.
- [ ] **AC-29** — A task that changes a screen has a `screenshot` check: before and after for an existing screen,
  design and result when a design exists, both when both apply. The acceptor lists the differences it sees. A
  missing picture needs an outside obstacle confirmed by the acceptor.
- [ ] **AC-30** — All text for people in both pages is in the task's language, including criteria, reasons and labels.
- [ ] **AC-31** — Reports and evidence remain after the task's worktree is removed.
- [ ] **AC-32** — The tester page is one self-contained file made from the same data: build, where to look, test data,
  steps with expected results, what was checked, what was not, nearby risks.
- [ ] **AC-33** — A mission never stops for the developer's look at a screen or another `needs_human` item. They are collected
  and shown together in the final report; the developer's "wrong" afterwards becomes new work through `/mission add`.
- [ ] **AC-34** — The time and number of agent calls added by acceptance are recorded per task and shown in the report
  details, so that the process can be made lighter from data.
- [ ] **AC-35** — T0 and small changes made in the main session without a pipeline end with a short chat report: what
  changed, what was checked, what was not, and a picture when a screen changed. Nothing else is required of them.

### Phase 4: measure

- [ ] **AC-36** — A repeatable set of seeded defects and known-good changes gives false-accept and false-reject counts
  with sample sizes, including defects placed next to the change.

Phase 5 (adapters) is described under *Capabilities and adapters*; it gets its own criteria when it starts.

## Affected Modules and Files

All in `plugins/v1rus-core` unless stated.

| File | Change | Notes |
|---|---|---|
| `scripts/v1rus-mission` | Modified | AC-1–AC-6, AC-18, AC-37; contract rules; redaction of output tails it commits |
| `scripts/v1rus-accept` | New | commands below; Python stdlib |
| `scripts/v1rus-clean`, SessionStart hook | New | *Storage and cleanup*, Phase 1 |
| `scripts/accept-patterns.json` | New | test globs, skip markers, assertions, snapshots, secret values |
| `agents/acceptor.md` | New | modes `contract`, `nearby`, `explore`, `final`, `full` |
| `skills/acceptance/SKILL.md` | New | procedure, schemas, fixed prompts for the acceptor |
| `hooks/accept-guard.py`, `hooks/hooks.json` | New / Modified | who may call `record`, `answer`, `approve`; the finish reminder on Stop |
| `hooks/mission-hooks.py` | Modified | contract protection |
| `hooks/charter.md` | Modified | one line: a claim without evidence is reported as not verified; short chat report (AC-35) |
| `commands/feature.md`, `commands/bugfix.md`, `commands/mission-step.md` | Modified | new stages, `request.md`, AC ids in `debug.md` |
| `skills/feature-pipeline/SKILL.md` | Modified | stages, STATE template, commits, generated report |
| `skills/finalize/SKILL.md` | Modified | the acceptor judges criteria in T1, T2 and final runs; milestone close keeps its own check |
| `skills/v1rus-workflow/SKILL.md` | Modified | finish rule, disposable checks |
| `agents/implementer.md`, `agents/test-writer.md` | Modified | no weakening of checks; disposable checks |
| `README.md`, `docs/CONVENTIONS.md`, root `CLAUDE.md` | Modified | document the new parts |
| `tests/test_accept.py`, mission and hook tests | New / Modified | see *Testing* |

## Technical Approach

### Flow

"Light" is T1 and a `/bugfix` with complexity up to 6 and no risk flag. "Full" is T2 and any other `/bugfix`.

| # | Stage | Who | Light | Full | T3 mission |
|---|---|---|---|---|---|
| 1 | `init`: base commit; save the request; write criteria | orchestrator | yes | yes | yes |
| 2 | Write the contract | planner (light: orchestrator) | yes | yes | yes; later milestones `pending` |
| 3 | Review the contract | acceptor `contract` | no, judged in stage 8 | yes | yes, and in every planning session |
| 4 | `freeze`, commit; take "before" pictures that no command can take later | script, orchestrator | yes | yes | yes |
| 5 | Code, self-check, `finalize` or review | as today | yes | yes | steps |
| 6 | `run` | script | yes | yes | at each milestone's end and in the final session |
| 7 | List nearby scenarios, then `run --nearby` | acceptor, script | in one call with 8, plus one `explore` call | acceptor `nearby` and `explore`, in parallel | final session, same as full |
| 8 | Judge | acceptor | `full`: checks, nearby, criteria | `final` | `final` |
| 9 | `report`, commit | script, orchestrator | yes | yes | final session |
| 10 | `finish`, push | script, orchestrator | yes | yes | runner re-runs, finishes, pushes |

Order inside stages 7–8: the acceptor records scenarios, the script runs them, the acceptor judges the results. In
`full` mode one acceptor call does all three; the `explore` call runs beside it and its scenarios are run and judged the same way.

A FAIL, or anything not proved, goes back to the author. The fix gets one `reviewer` pass over its own diff, and
stages 6–9 run again. After two failed rounds the task is blocked, gets a report and stays unfinished; the branch is pushed so that the work is not lost. In a mission the
existing attempt limits apply. Self-checking by the author stays, as the cheapest way to find errors early; it never
sets a verdict.

A T0 raised to T1 already has code: `freeze --late "<reason>"` accepts that, the reason is shown in the report, and the
contract review becomes mandatory.

### Files

```
.claude/tasks/<slug>/            committed
  request.md                     the developer's words and interview answers; secrets as [redacted: <kind>]
  requirements.md | debug.md     criteria as `- **AC-1** — ...`
  acceptance.json                contract
  narrative.json                 the author's text for the report
  REPORT.md                      generated
<main checkout>/.claude/reports/<slug>/   not committed
  REPORT.html  TESTER.html
  disposable/<path in project>   disposable checks
  before/                        pictures taken before coding
  reviews/  runs/<run-id>/{result.json,logs/,artifacts/}  answers.json
.claude/acceptance.config.json   committed, optional
~/.config/v1rus/adapters.json    personal, optional (Phase 5)
~/.config/v1rus/approved.json    hashes of approved commands
```

The main checkout is the first entry of `git worktree list --porcelain`. When it is bare, not writable or inside a
`.git` directory (submodules), use `${XDG_STATE_HOME:-~/.local/state}/v1rus/reports/<repo>-<path hash>/<slug>/`. The
script adds `.claude/reports/` to the repository's `info/exclude`. Logs and artifacts of the last three runs are kept,
of older ones only `result.json`.

**Paths.** One helper checks all of them. A slug matches `[a-z0-9][a-z0-9-]*`. Other paths are relative, resolve inside
their declared root after following links, and are regular files. `attach` may read from outside the project, but only
pictures (not SVG), video and plain text, never a secret-file name.

### Contract

```json
{
  "schema": "v1rus.acceptance/v1", "slug": "login-double-tap", "version": 1, "kind": "bugfix",
  "language": "ru", "base": "<sha set by init>",
  "criteria": [
    {"id": "AC-1", "checks": [{
      "type": "command", "run": "<project test command for this test>",
      "proves": "two taps during a request send one request",
      "fails_if": "the button stays active while the request runs",
      "expect": {"tests": {"report": "**/test-results/**/*.xml", "min": 1}},
      "red": {"mode": "base", "overlay": ["<regression test file>"], "match": "expected 1 but was 2"}
    }]},
    {"id": "AC-2", "checks": [{
      "type": "screenshot", "compare": ["before"], "screen": "login", "states": ["loading", "error"],
      "proves": "the button shows progress", "fails_if": "it looks active"}]},
    {"id": "AC-3", "checks": [{"type": "manual", "ask": "Sign in with a fingerprint on a phone",
      "why": "an emulator cannot do it"}]}
  ],
  "amendments": []
}
```

| Type | Decided by | Rules |
|---|---|---|
| `command` | exit code and `expect` | `expect` is required: `output` (regex) or `tests` (JUnit XML glob, minimum executed). `disposable` lists files overlaid from the report home |
| `screenshot` | a person | `compare`: `before`, `design` (with `reference`) or both. Phase 3; until then `validate` asks for `evidence` |
| `evidence` | a person | a file the agent attaches: video, log, picture from a device |
| `manual` | a person | `ask` and `why` are required |
| `pending` | — | names a `milestone`; mission only; may stand next to real checks. (`red` has its own `pending`, see *Red proof*) |

- Criterion text lives only in the requirements. The two id sets must be equal.
- "This screen must not change" is a `command`: the project's own screenshot tests return an exit code.
- `"gate": false` on `screenshot` or `evidence` makes it an illustration when another check proves the same criterion;
  the acceptor confirms that.
- `validate` rejects `|| true`, `|| :`, a trailing `; true` or `; exit 0`, background commands, and commands matching the
  guard patterns of `git-guard` and `secrets-guard`.
- `"obstacle": "<reason>"` on a check, added by an amendment, says that something outside the task prevents it (no device,
  no service, no way to take a picture) and what was tried. The script then sets `unverified`; until the acceptor confirms the
  obstacle, `finish` counts it as `not_proved`.
- A check may name the `milestone` by which it is due; without one it is due at the end.
- `"language"` is stored by `init` and selects the language of labels and texts.
- A `pending` left at the end is `not_proved`.
- `validate`, `freeze` and `record contract` read the working-tree file. `run`, `report` and `finish` read the commit,
  except `report --blocked`.

**Amendments.** A wrong check is corrected, not bypassed: raise `version`, add
`{"version": 2, "criterion": "AC-1", "reason": "..."}`, get an acceptor `contract` review of that blob. Allowed in any
flow at any stage after freezing. Filling a `pending` check or a `red` that could not be known before the test was
written is an amendment with the reason `planned`. Weakening shows up by itself, because the report prints both forms.

**Base.** Used for the diff, the red proof, nearby comparison and "before" pictures. If the stored commit is an ancestor
of `HEAD` and the default branch was not merged since, it is used as is; a later squash does not change that.
Otherwise the merge-base of `HEAD` and the default branch is used and the report says so. No resolvable base: INVALID.

### Project settings (`.claude/acceptance.config.json`)

```json
{
  "setup": "<prepare a fresh copy, e.g. install dependencies>",
  "copy": ["local.properties"],
  "workspace": "clean",
  "timeout_min": 30,
  "capture": "<command that writes one PNG>",
  "tests": {"globs": [], "skip_markers": []},
  "nearby": {"obvious": 5, "explore": 5}
}
```

Every key is optional. `/feature` proposes missing values in the opening interview and never invents a command. `copy`
names ignored files the build needs. The script copies them without printing them and adds their values to redaction;
private keys and keystores, `.ssh` and `.netrc` are refused.

**Approval.** Adapters always; `setup`, `capture`, `copy`, `env.sh` and the contract when their commits are not by the local git
user, need a one-time approval of their hash (the run writes its own `env.sh`, asking for each would only train the hand). Without it `run` returns INVALID and prints the commands. `v1rus-accept approve` stores
the hash locally. For a mission this happens before it is detached.

### `v1rus-accept`

| Command | Effect |
|---|---|
| `init <slug>` | create the contract skeleton and record the base |
| `validate <slug>` | schema and rules |
| `freeze <slug> [--late <reason>]` | validate, compare product files with the base, require the review where the flow needs it, scan for secrets |
| `run <slug> [--milestone M] [--nearby] [--confirm]` | execute checks; `--only AC-N` is for work in progress and never counts for `finish` |
| `record <slug> contract\|nearby\|explore\|final\|full` | the acceptor's JSON from stdin; bound to the contract blob (`contract`) or the subject. `full` must hold a judgement of every check, every nearby result and every criterion |
| `attach <slug> <AC-N> <file> --note [--side before\|after --screen S --state T]` | copy evidence, record its hash; `before` is bound to the base, everything else to the subject |
| `answer <slug> <item> ok\|wrong\|accept-risk --note` | the developer's decision |
| `approve <slug>` | approve commands on this machine |
| `report <slug> [--blocked <reason> --tried <text> --question <text>]` | build the reports |
| `finish <slug> [--check]` | verify everything under *Finish* and write the status to `STATE.md`; `--check` only verifies |

**Verdicts per check**, worst first; a criterion takes its worst check:

| Verdict | Meaning |
|---|---|
| `fail` | the product is wrong |
| `error` | the check or the environment broke |
| `not_proved` | nobody showed it: flaky, vacuous, still pending, or the acceptor is not convinced |
| `unverified` | an outside obstacle, named and confirmed by the acceptor |
| `needs_human` | material is ready, a person decides |
| `pass` | proved, or confirmed by the developer |

| Exit | Overall | When | Finished |
|---|---|---|---|
| 0 | PASS | all pass, nearby included | yes |
| 1 | FAIL | any fail, regression, unjustified test change or `not_proved` | no |
| 2 | ERROR | none of the above, some error | no |
| 3 | PARTIAL | only `unverified` or `needs_human` left | yes, shown as "waiting for you" everywhere |
| 4 | INVALID | bad contract, settings, approval or arguments | no |

`fail` means a fresh test report with failed tests, or, for an `output` check, a non-zero exit. A non-zero exit without a fresh
test report, a timeout or an unmet `expect` is `error`. An environment that cannot be repaired is not an endless ERROR: the
check gets an `obstacle`.
`accept-risk` turns any item except INVALID into an open item of a PARTIAL result, with the risk at the top of the report.
`wrong` is `fail`. Answers lapse when the subject changes.

**Running.**
1. Refuse while product files are uncommitted. Create a detached worktree of the commit under
   `${XDG_CACHE_HOME:-~/.cache}/v1rus/accept/`, initialise submodules, copy the `copy` files, run `setup`. Remove it at
   the end with `--force`; remove leftovers of dead runs at the start.
2. Overlay disposable files. They may not replace a tracked file or pass through a link.
3. Run each command with `bash -o pipefail -c` from the copy's root with the task's `env.sh`, no stdin and a timeout that
   kills the process group. A timeout is `error`.
4. For `tests`, delete files matching the glob in the copy before the command, then count executed, failed and skipped.
5. Redact logs, JUnit text and every excerpt: values of environment variables named like KEY, TOKEN, SECRET, PASSWORD or
   CREDENTIAL; values from copied files; bearer and basic headers, passwords in URLs, JWTs, private key blocks, common
   token prefixes. Cap a log at 5 MB, keeping both ends. Committed files get exit codes, test names and log paths, not
   raw output.
6. Append the run. Results are never overwritten.

`"workspace": "in-place"` is for projects that cannot build from a second checkout. It requires a completely clean tree,
and the report says so.

**Red proof.** `base` checks out the base and overlays the listed test files. `revert` takes the commit and restores the
files in `red.restore` from the base, or applies `red.patch`, a patch that removes only the fix, when fix and new API
share a file. The command must exit non-zero and its output must match; otherwise the check is `error`. A `bugfix`
contract has at least one `red`. Before the test exists it may be `{"mode": "pending"}`, which is `not_proved` until filled. A test
that needs new API or a stub uses `revert`, because the base cannot compile it; `red.patch` is a file in the task folder. A bug reproducible only on a device is the existing tracked exception and is `manual`.

**Screenshots.** The capture command runs once per state with `V1RUS_SCREEN`, `V1RUS_STATE` and `V1RUS_OUT` (the PNG to
write), on the base and on the commit. Fixed size, theme, locale, font scale, data and disabled animation are the
command's responsibility. The script removes the output first and requires a new valid PNG. Equal files where a change
is expected are `not_proved`: "the screen did not change". Without a capture command the agent takes the "before"
pictures at stage 4 and the "after" ones at stage 6 with `attach --side`. The check stays a `screenshot`; the pictures are
labelled "taken by the agent".

**Finish.** For the subject of the current commit: a complete run; nearby and explore results; the acceptor's final record; an
acceptor review of the current contract blob (in the light flow the `full` record counts); PASS or PARTIAL; no secret in the
task folder; unchanged disposable files of the contract and of the nearby scenarios; a report generated after all of these. A
mission also needs the runner's `--confirm` run. On success the script writes `Status: finished` or `Status: finished, waiting
for you (N)`; this line is written by nothing else, and any other task is `in progress` or `blocked`. A later product commit
makes the status stale, which `status` and the next session start report.

### Test-change guard

Compares base and commit using `accept-patterns.json` plus the project's additions, follows renames, and lists what AC-13
names. These are signals, not bans: legitimate work changes tests. The acceptor marks each `justified` or `unjustified`
with a reason. Mocks that replace the tested thing and hard-coded expected values cannot be found this way; they are an
explicit question of the final judgement, which also reads the disposable files.

### The acceptor

Tools: Read, Glob, Grep, Bash, Write; the session's model. It writes only to the report home; a product change by it shows
up as a dirty tree and stops the run. It receives the slug, the mode and paths of the request, requirements, contract,
diff range and results. It does **not** read the author's account: `progress.md`, `decisions.md`, `narrative.json`, agent
memory. Prompts are fixed in the `acceptance` skill; the caller fills in paths only.

- **`contract`.** Does every wish in the request have a criterion? Would each check fail if the criterion were broken? Is a
  build or text search passed off as proof of behaviour? Does a screen change have a `screenshot` check (before Phase 3: `evidence`)? Is `manual`
  unavoidable? Is the complexity score too low? Per criterion `ok` or `reject` with a concrete better check. Two rejected
  rounds: ask the developer; in a mission, block.
- **`nearby`.** See below.
- **`explore`.** One separate call that does not see the obvious list's reasoning. It asks what nobody would think of: order and
  timing, repeated or interrupted actions, unusual data, upgrade from an older version, two features meeting. At most five
  scenarios, each with a possible path from the change to the breakage. "Nothing found" with what was considered is a valid result.
- **`final`.** Per criterion: `confirmed`, `not_proved`, `obstacle` (confirming the one the contract names) or `broken` with a
  reproduction. Before a check of its own it writes the expected result. It judges test changes, lists visible
  differences between pictures, and writes `headline`, `summary`, `try_it` and the tester's part in the task's language.
  Style remarks belong to `finalize`.
- **`full`.** All of the above in one call, for the light flow. A `reject` of a check here is `not_proved`. Its record
  also serves as the contract review of AC-11, except after `freeze --late`.

`accept-guard.py` (PreToolUse) reads `agent_type` from the hook input and denies `record` to anyone but
`v1rus-core:acceptor`. `answer` and `approve` return `ask`, so the developer sees and confirms them; in mission sessions
they are denied. The same file holds the Stop reminder.

### Nearby check

The acceptor starts from the actual diff and looks in five directions: other users of the changed code; other states of the
same screen or operation (error, empty, offline, repeat, back); steps before and after it in the user's path; shared data
and cache; outside contracts (API, stored formats, older clients).

```json
{"id": "N-1", "direction": "other users", "link": "src/ui/Button:41 -> src/register/Form:88",
 "scenario": "registration can be submitted again after an error", "check": {"type": "command", "...": "..."}}
```

- `link` is required: scenarios are chosen by a demonstrable connection, then by risk. The obvious ones come first, at most five by default;
  candidates left out are listed in the report. `explore` scenarios may give a hypothesis instead of a proven link.
- Existing tests first, then disposable checks, then attached evidence, otherwise `unverified` with the obstacle.
- The script runs them on the commit. Only for those that fail does it build the base copy and run them there:

| Commit | Base | Meaning |
|---|---|---|
| pass | not run | fine |
| fail | pass | regression: FAIL, back to the author |
| fail | fail | pre-existing: reported, not fixed without being asked, does not lower the verdict |
| fail | error | no baseline: treated as a regression unless the acceptor shows it is older |

### Finished, not blocked

Acceptance decides whether a task is finished. It does not stand in the way of `git push`: pushed work survives a crash or a
reboot, and an unfinished branch is normal. `git-guard` keeps only its present rules.

What makes the rule hold without a push gate:
- **Mission:** the runner alone records `done`, and only after `finish` succeeds.
- **`/feature`, `/bugfix`:** a Stop hook looks at the task of the current branch. When development is ticked in `STATE.md`, and
  there is neither a valid `finish` nor a blocked report, it returns the missing item once per subject, so the agent continues.
  It never loops: the second stop is allowed and the status stays "in progress".
- **Next session:** the session start names tasks of this project left unfinished, in one line each, as it does for missions.
- The final message takes its verdict line from `finish`, not from the agent.

One exception concerns secrets, because a pushed secret cannot be taken back: the runner scans the task folder before each push
and, on a finding, holds the push, continues the mission and notifies the developer.

### Storage and cleanup

Measured on the developer's projects on 2026-12-23: a screenshot is about 130 KB on average, and a report with 40 embedded pictures
2.6 MB. One mission's `runtime/` had grown to 793 MB, 735 MB of it in its `gate/` folder, where repeated application
packages of about 58 MB each were the largest files.
So reports are cheap; copied build outputs, videos and forgotten checkouts are not. Expected without video: a few megabytes per task.

`v1rus-clean` runs from the SessionStart hook in the background, at most once a day per repository, and after every finished task.
It needs no scheduler and no IDE.

| What | When it goes |
|---|---|
| Clean copies made by `run`, with their build outputs | right after the run; leftovers of dead runs at the next start |
| Build outputs (packages, archives, binaries over 5 MB) in `runtime/` of a finished mission | after 3 days |
| The rest of `runtime/` of a finished mission, except `runner.log` and `runner.json` | after 14 days |
| Logs, videos and raw artifacts of finished tasks | after 14 days; before that only the last three runs are kept |
| `REPORT.html`, `TESTER.html` and their pictures | after 180 days; `REPORT.md` stays in git |
| Anything above 500 MB per project | oldest finished tasks first, reports last |

- **Works in any project without setup.** The table covers v1rus's own folders and is the same everywhere. What else grows in a
  particular project the agent finds itself: at the end of a task, when the project's ignored files exceed the limit, it looks for
  outputs that the project's own tools can rebuild (from the build files and ignore rules), and records them in
  `acceptance.config.json` under `"storage": {"rebuildable": []}`. The report names every new entry. From then on `v1rus-clean`
  handles them like build outputs, when no task or build is running.
- An entry must be ignored by git, inside the project and rebuildable by a known project command. Settings, keys, local
  databases, downloaded data and anything doubtful are never recorded; they are only mentioned with their size.
- Apart from that list, cleaned are only the report home, the script's cache folder and `.claude/tasks/*/runtime/`, in the main
  checkout and its worktrees. Links are not followed. A path tracked by git is never deleted.
- "Finished" means `finish` or a mission with status `done`. A task that is open, blocked, paused or waiting for the developer
  is kept, whatever its size; above the limit the developer is told which task takes the space.
- Everything is checked again right before it is deleted. When something cannot be determined (no git index, unreadable
  settings), nothing is deleted. Repositories, worktrees and mounts inside a folder are never touched.
- Phase 1 cleans `runtime/` and the recorded list; clean copies, reports and pictures are added by the phases that create them.
- What was deleted goes to `.claude/reports/clean.log`. More than 100 MB freed is mentioned in one line at the session start.
- `v1rus-clean --dry-run` prints the list. The numbers can be changed in `acceptance.config.json` under `"storage"`.
- Step sessions are told to refer to build outputs by path and hash instead of copying them.

### Missions

- `acceptance.json` joins `PROTECTED`. Planning, close and final sessions may change it only as an amendment with a
  positive review of the new blob; any other difference is restored. A planning session has the checks of its milestone
  reviewed before `done`.
- When a milestone's own check is green, the runner also executes `run --milestone M`, so a wrong check appears early. It
  covers only checks due by `M`; `pending`, human items and later checks do not count. A `fail` or `error` queues a replan under the
  existing limit for red milestone checks.
- Missing approval of commands (for example, `env.sh` changed) blocks the mission at once and prints the `approve` command; it is
  not retried.
- For `final`, "a new commit was made" is replaced by "a complete run, records and report exist for the current subject".
  `finish_final` then executes `run --confirm`, regenerates the report, commits it and calls `finish`; only after that is
  `final.status = done` saved. A failure goes to `failed.md` and another final session, up to `attempts_per_step`.
  When the failure was flaky, that session makes the check stable (a commit or an amendment of the command) or marks `blocked`;
  repeating the run unchanged cannot succeed.
- **Pushes (AC-37)** happen after the runner has committed its own bookkeeping. The runner already never amends a commit that a
  remote-tracking ref holds, so later commits simply follow. Never a force push; a rejected push is reported, not resolved.
- A mission without a contract keeps AC-1.
- Every ending except `stopped` produces a report; a blocked one through `report --blocked` without a model call.
- The end notification carries the verdict: "finished, 3 items wait for you", never plain "done" for PARTIAL.

**Failure signature (AC-6).** Session kind and id plus the last 40 output lines with paths, numbers, hex ids and timestamps
normalised, hashed. Counts of failed tests and errors stay in: fewer than last time is progress. Only the runner's own
evidence counts (a red check, no outcome), never a session's free-form note. Second occurrence: the next session runs on the session's model. Third: blocked.

### Reports

`REPORT.html`, in this order:
1. **Headline, summary, verdict** with counts; accepted risks.
2. **What is needed from you**: every `needs_human` and `manual` item and open decision; "nothing" when empty. Each says how
   to answer: a sentence to the agent in chat is enough.
3. **What changed**: before/after or design/result, at most six picture pairs, the rest in a collapsed gallery. Without a
   screen: request and response, wrong and right behaviour, or measurements before and after.
4. **See it yourself.**
5. **How it was proved**: criterion, method, result, link to the log.
6. **Checked nearby**: scenarios, why these, results, pre-existing problems.
7. **Not verified**, with obstacles.
8. **Collapsed**: assumptions and decisions, how it was done, test changes, amendments, runs, added time, commit.

- The author writes only `narrative.json`: `{"how": [], "technical": []}`, marked "from the author". `ASSUMPTION:` and
  `DECISION:` lines are copied by the script.
- `proves`, `ask`, reasons and scenarios are written in the task's language; script labels come from a table with Russian
  and English.
- One static file, relative links, no scripts, no network, a CSP that allows only local pictures and inline styles, light
  and dark theme, readable at 360 px. Inserted text is escaped for HTML and, in `REPORT.md`, for Markdown. Links are made
  only from paths the script created; other addresses are plain text. The difference view overlays two pictures with CSS
  blending, so no image library is needed.
- `REPORT.md` holds the same facts without pictures and replaces the hand-written report.
- `report --blocked` works at any stage, without a run, record or narrative. It reads the
  working tree, takes the headline from a template, takes what was tried and the question from its options (in a mission from
  `failed.md` and `blocker.md`), and lists
  finished and unchecked criteria, uncommitted files, the last failure, what was tried and one question. The task
  stays unfinished.

The final chat message is at most six lines: headline, verdict, what is needed, link to `REPORT.html`.

### Tester page

`TESTER.html` has its pictures embedded, so it can be sent as one file (reduced count above 10 MB, with a note). It leaves out agent
decisions, code details and logs. The developer sends it; v1rus publishes nothing.

### Capabilities and adapters (Phase 5)

v1rus asks for a capability, never for a tool by name. An adapter is a small program outside this repository that connects one
tool. Without any adapter everything above works.

| Capability | v1rus gives | Adapter returns | Without it |
|---|---|---|---|
| `capture` | screen, state, output path | a PNG | pictures attached by the agent, or an obstacle |
| `tracker` | events `task.started`, `task.finished`, `task.blocked`, `defect.found` | id and link | the report only |
| `show` | path of `REPORT.html` | — | a link in chat |

- **Order:** project settings, then the developer's `~/.config/v1rus/adapters.json`, then nothing. Personal adapters are never
  written into a repository or required from colleagues.
- **Protocol:** `<command> <capability>` with JSON on stdin and JSON on stdout, 20 seconds (`capture`: the time of a check, it may
  have to build). Adapters named in project settings need the developer's approval like every other command from a repository. A tool available only through MCP
  is used by the agent, and its pictures are labelled accordingly.
- **Failure of an adapter never changes a verdict or stops a task;** the report mentions it.
- **Local tracker.** `defect.found` is sent for pre-existing problems found nearby and for problems of the task that stay open
  (blocked or accepted risk), not for those fixed on the way. It carries title, steps, expected and actual, origin (`in-scope`,
  `neighbour`, `pre-existing`), evidence and a fingerprint, so repeats do not create duplicates. `task.finished` carries
  headline, verdict, open items, the report and main pictures, not logs or video. A local tracker enabled for a project needs
  no confirmation per write. The developer's rejections of defects feed the measurements of Phase 4.
- Adapters for a specific IDE, tracker or device tool live in their own repositories with their own specs.

## Technical Constraints

- Python standard library only; must run on the Python version of the project's CI (3.9 at the time of writing).
- Linux and macOS first. On Windows `run` needs Git Bash; without it the result is INVALID with that reason.
- No product, company or device-tool names and no internal hosts in the plugin.
- The script never calls a model or the network.
- Each phase is a separate branch with its own `v1rus-core` minor bump.
- Before building `accept-guard.py`, confirm with one live run that `agent_type` arrives for a plugin subagent as documented
  and that `ask` prompts in the permission modes the developer uses. If `ask` does not prompt in a mode, deny there and print
  the command for the developer to run.

## Testing

- `tests/test_accept.py` on temporary repositories with shell commands as checks: every verdict and exit code; dirty tree; an
  untracked file that would make a check pass; zero tests; a stale JUnit file; `|| true`; timeout; red proof in each mode;
  compile error in red; flaky; corrected check not flaky; changed disposable file; amendment with and without review; base
  after merge, rebase and squash; late freeze; raised tier; report commit keeping `finish` valid; submodule; worktree removal;
  paths leaving their root; redaction; escaping; unapproved settings; blocked report at each stage.
- Hooks: the Stop reminder fires once per subject and never loops; old task; `record` by the orchestrator and by the acceptor; `answer`.
- Cleanup: open, blocked and waiting tasks kept; tracked files kept; links not followed; size limit; dry run; two cleaners at once; a rebuildable
  entry that is tracked, outside the project or in use is skipped.
- Runner: AC-1–AC-6 and AC-18 with the fake `claude` of the existing tests; an amendment in the final session; a confirm run
  that fails once; restart between confirm and push; push after a milestone
  and none after a step, rejected and offline pushes; no amend of a pushed commit; a secret holding the push.
- One live run per flow on a small demo project: T1 with a changed screen, T2, `/bugfix`, a mission. Record the added time.

**Seeded set (Phase 4).** Start with 30 defects and 30 good changes: vacuous check, dropped criterion, weakened test, zero tests,
wrong screen, unfinished behaviour, and at least 8 regressions next to the change. Report counts with intervals: 0 misses out of
30 still allows a real rate of about 11%. Rerun when the model or the acceptor's prompt changes. It costs model calls, so it is
started by hand.

## Decisions Made

| Decision | Choice | Rationale |
|---|---|---|
| Who decides "done" | script and acceptor, never the author | developer's decision |
| Scope of v1rus | rules and verdicts; the project gives commands | developer's decision |
| Low complexity | disposable checks | developer's decision |
| Finished means reported | `finish` requires a report; blocked tasks get one | developer's decision |
| Unfinished work and push | never blocked, only not finished | developer's decision; pushed work survives a crash |
| Checks inside a mission | quick after a step, full at the end of a milestone, all again at the end | developer's decision; a step often shows its result only together with later ones, and a forced check invites a fake one. Six real missions: step checks took 9 % of the time, and about 26 of 455 did not end with an accepted step |
| Mission pushes | after every milestone, not after steps | developer's decision; steps are too frequent, and their commits already survive a reboot on disk |
| Screens in a mission | reviewed together at the end | developer's decision |
| Cleanup | inside v1rus, automatic | developer's request; an IDE automation would tie it to one tool |
| Jira and Confluence | not now | developer's decision |
| What broke nearby | obvious scenarios, plus one agent looking for non-obvious ones | developer's decision |
| Tools around v1rus | capabilities with outside adapters | developer's decision: the harness stays high-level |
| Who writes the headline | the acceptor | the most-read text must not be the author's own account |
| Small tasks | two acceptor calls at most, base copy only when needed | a heavy process would be avoided, and the report lost with it |
| Not proved | not finished | otherwise a task with no proof at all would pass |
| Check types | four, plus `pending` | tests, UI flows and baseline tests are all commands |
| Extra tiers | none | T0–T3 and complexity already exist |
| Contract format | JSON for the method, criteria stay in Markdown | machine-readable without duplicating text |
| Test edits | disclosed and judged, not blocked | legitimate features change tests |
| Pictures | a person decides; a model only lists differences | models miss small differences |
| Second model | not by default | the evidence found shows no clear gain over a fresh context |
| Evidence storage | folder in the main checkout, not git | survives worktrees, easy to find, keeps git small |
| Signed evidence | no | the agent could read the key |

**Assumptions** (reversible defaults, not discussed in detail)
1. The storage periods and the 500 MB limit; two failed rounds before a task is blocked; five scenarios per nearby search.
2. A secret found in the task folder holds the runner's push until the developer looks.
3. Reports with pictures exist on one machine only.

### Refined after an independent review (2026-12-24)

The review ran the script against itself; every point has a test in `tests/test_accept_holes.py` or `test_accept_mission.py`.
Where this list and the text above differ, this list holds.

- **Base.** `init` takes the newest of the fork from main/master/develop and the last accepted commit on the branch, not `HEAD`.
  Work committed before the contract is therefore visible: it needs `--late` and its changed tests are judged.
- **Untracked files** stop nothing, because the checks run on a clean copy; the report names them. Files the developer had
  modified before `init` are remembered and stop nothing while they stay as they were.
- **Changed tests.** Any existing test file with removed or changed lines is listed, not only one with fewer assertions.
- **Old problems.** The acceptor can lower `pre_existing` to `not_proved`: a new feature that is broken also fails on the base.
- **Flaky** also covers nearby scenarios, and whitespace in a command does not make it another check.
- **A review of the contract** is bound to the texts of the criteria as well as to the checks.
- **`red`** may be missing in a bugfix only when AC-1, the bug itself, is `manual`.
- **A `pending` check** fails the milestone it belongs to.
- **Uncommitted** changes of `env.sh` or of the contract make `run` INVALID.
- **Exit 126/127** (no such program) is `error` and never counts as a first failure.
- **The `storage` key** of the settings is not part of the product: writing cleanup rules after acceptance keeps it valid.
- **Copied secrets** are removed from what is stored; the comparison uses the real output.
- **Deleting** is limited to untracked JUnit files inside the project; the script removes only its own worktree entry.
- **A refused mission plan** takes its contract amendment with it (`v1rus-accept restored`).

### Refined after three attacking agents (2026-12-24)

Tests: `test_accept_holes.py` (`TestAttacks`), `test_mission_holes.py`, `test_guard_cases.py`, `test_clean.py`.

- **A refused criterion** can be accepted only by an answer to the criterion itself, not to one of its checks.
- **The criterion texts, `base` and `kind`** are part of the frozen contract; `freeze` compares `base` with what `init` wrote.
- **Disposable files** are remembered at the review of the contract; the judge is told which changed since.
- **Flaky** works in both directions, also when a single check failed later. An earlier refusal on the same code is in the report.
- **Links** as a task or report folder are refused, and so is a report folder that git tracks.
- **Approval** of commands is bound to the content of the project's scripts they name.
- **Missions.** After every session HEAD must be on the mission's branch with all earlier commits in it, else the work does not count
  or the mission stops. A rejected plan resets nothing when the open files could not be put aside. What a session changed in the plan
  files is put back also when a usage limit or a stop interrupted it. One mission per working tree. A git-ignored task folder is
  refused at the start.
- **Searches run once.** A live mission spent 18 minutes on seven searches: every fix cancelled the last one, and the next found one more rare
  case. Now a search holds while the later changes stay under 150 lines and half of what it covered (at least 20), the criteria stay the
  same and history was not rewritten. Its scenarios are run again on every state; the report says that nobody searched anew.
- **Cleaning** follows `rebuildable` only from the main branch, and never deletes a build younger than three days.

### Refined for speed (2026-12-24)

Acceptance took a third to a half of a task, nearly all of it agents working in a row; the checks themselves took seconds.
Where this section and an earlier one differ, this one holds.

| Topic | Decision | Why |
|---|---|---|
| Contract review | full flow: beside the coding, `freeze` no longer waits, `finish` does; two reviews at most, then `final` decides about a refused check. A mission keeps the review before `freeze` | three rounds in a row cost 4 minutes of 23; at night nobody corrects a contract |
| Second review | only criteria that changed | an accepted check does not get worse by itself |
| Searches | beside the first reviewer, on the committed code | they wait for nothing the reviewer finds; a small fix keeps them, amended commits included |
| Non-obvious search | by risk in the light flow, decided by the script from the diff or asked for by the `nearby` acceptor; the report says when it was left out | developer's decision |
| Final judgement | scenarios that passed need no words; a refused record names every mistake and is corrected in place (`--fix`) | one misplaced field cost 22 s of 240 |
| Reviews bound to what was read | a record is refused when code or contract changed since its `brief` | needed once work runs side by side |
| Rust | no `cargo check` after an edit; clippy and tests before the session stops, in a mission at the milestone | 765 real edits waited 45 minutes |

### Medium changes without a pipeline (2026-12-24, owner's decision)

Changes AC-35 for medium work. A developer who just writes "do this" gets no question and no process, but the author's word is not enough either.
- **The script decides, not the agent.** `v1rus-look` remembers the working tree at the start of the session and measures at Stop what the session changed:
  25 product lines, more than 3 files, or 5 lines with a risky word make it medium. Pulled commits and switched branches do not count.
- **One look.** A fresh acceptor reads the developer's words from the session log (not the author's retelling) and the diff, runs the change, tries the
  likeliest breakage. No contract, no commit, no page; the result goes into the closing chat report.
- **A reminder, not a lock.** The hook speaks once per state; unfinished work, a wait or the developer's "no check" pass. Two looks at most.

### Missions stay autonomous (2026-12-24)

Acceptance had added stops a mission did not have before. None of them may need a person at night:

| Stop | Now |
|---|---|
| settings written by a session needed an approval | only values from someone else's commit do; adapters always |
| a foreign command was asked about at the first milestone | asked before the first session, while the developer is there |
| a project that does not build in a clean copy made every check red | tried before the first session; the checks then run in the project folder, what needs the old code is left for the developer |
| one stubborn check of the contract blocked its milestone and all later ones | after the limit the mission goes on; the final session has to settle it, `finish` still refuses a red check |
| steps that repair a red milestone check counted as plan growth and paused | up to two steps per repair do not count |
| a contract refused twice blocked the mission | it goes on; the open wish stands in the report and `final` judges the result |
| a plan grown past twice its size paused at once | the first time the mission goes on and logs a decision; the second time it pauses |

**Night mission** (owner's decision): the developer is not reachable at all. It is a name, not a mode: every mission works that way, and the words
only settle T3, no pause between milestones and no questions after the start.

Nothing here turns a red check into a pass: the verdict at the end is as strict as before.

## Out of Scope

- Object storage, a database index and retention classes for artifacts.
- Publishing to Jira or Confluence. A later option: a comment in the ticket and one page per task, made from `TESTER.html`, with the
  developer's approval of the text and destination and never from a mission. A `publish` capability would carry it.
- Starting emulators or multi-component testbeds; that belongs to the parked testbed work, whose exit codes this spec reuses.
- A memory curator, a skill evaluation framework, mutation testing.
- Protection from deliberate forgery; running acceptance in CI is a possible later step.
- The adapters themselves, and porting to another harness. File formats and the script do not depend on the mission runner.

## Open Questions

- [ ] How long does a clean copy take on a large mobile project? *Non-blocking, measured in Phase 2 before acceptance becomes
  mandatory.*
  - Recommendation: keep `clean` as the default, `in-place` only where it is too slow.

## Delivery Order

1. **Phase 1** — runner and `/bugfix` holes, pushes after milestones, cleanup. Useful alone.
2. **Phase 2** — contract, script, acceptor, nearby check, `finish`, and a minimal `report` that generates
   `REPORT.md` with the content of AC-26 and AC-27, including `--blocked`. Screens are `evidence` until Phase 3.
3. **Phase 3** — `REPORT.html`, screenshots, tester page.
4. **Phase 4** — seeded set and tuning by its results.
5. **Phase 5** — capabilities and adapters; the local tracker first.
