---
name: finalize
description: |-
  Code-quality pass over the current branch: a review-and-fix loop (built-in /code-review scan, reviewer, /simplify, optional pr-review-toolkit, expert-reviewer lenses) with /check between phases; exits PASS or ESCALATE. Use after implementing, before acceptance or a PR.
---

# Finalize

Multi-round review-and-fix loop over **how** the code is written. Functional acceptance (unless the
caller passes an acceptance input, see Phase A) and "does it build" are not its job (`/check` owns the latter). Each tool below catches a class the others miss,
so none is optional by taste — only by the skip rules stated here.

Author fixes broken tests (`v1rus-workflow` skill): a `/check` failure after a fix is repaired in the
same round; a round cannot end PASS with red tests.

## Inputs

- `slug` — artifact naming. Reads the current branch, never switches.
- Context artifacts (optional): a plan path passed by the caller is authoritative — e.g. the
  `/feature` pipeline passes `.claude/tasks/<slug>/architecture-plan.md` and `test-plan.md`. Only
  when none is passed, discover `.claude/tasks/<slug>/plan.md` (from `write-plan`) or, for a bug fix, `.claude/tasks/<slug>/debug.md`. A passed test plan replaces
  `docs/testplans/<slug>-test-plan.md` in the coverage audit.
- Diff: write `.claude/tasks/<slug>/diff.txt` from `git merge-base origin/<base> HEAD`, where `<base>`
  is the remote's default branch (`git remote show origin`, fallbacks main / master / develop).
  Generate with `git diff -M`. `--base <sha>` replaces the merge-base (a mission milestone's start).

Flags: `--max-rounds N` (default 3) · `--allow-warn` (stop after one round on WARN-only) ·
`--deep-scan-effort <auto|low|…|max>` · `--skip-deep-scan` · `--skip-experts` ·
`--coverage-audit` / `--skip-coverage-audit` · `--skip-security-review "<reason>"`.
Every skip flag is recorded verbatim under *Acknowledged risks*.

**Profiles** (missions; a profile's skips are recorded as the profile name, not as risks):

| Profile | Use | Changes |
|---|---|---|
| `milestone` | a mission's close session, with `--base <milestone start>` | Phase 0 at medium (high on a narrow security trigger); Phase A with the milestone's ACs; Phases B and C and the coverage audit skipped; Phase D only the security lens and only on a narrow trigger; one round. Receipt `finalize-<M>.md`. The cross-cutting checks run once at the mission's end |
| `final` | a mission's final session, with `--ranges <a..b,...>` | Phase 0 only over the listed ranges, one scan per range (the large milestones; the others were scanned when they closed); every other phase as above over the whole branch diff |

No profile: everything as described here.

## Loop

```
Phase 0 (once)  built-in /code-review, report mode → keep correctness findings only → Round 1
Round N:
  A  reviewer                          → fix BLOCK → /check
  B  /simplify (applies fixes)         → /check
  C  pr-review-toolkit (if installed)  → fix BLOCK → /check
  D  expert-reviewer lenses + coverage audit (conditional, parallel) → fix BLOCK → /check
  BLOCK left → round N+1 (≤ max-rounds) → else ESCALATE;  none → PASS
```

**Grading** (all phases). Findings use the `reviewer` rubric: severity critical / major / minor,
confidence 0/25/50/75/100. critical ≥ 75 → BLOCK, fix now. major ≥ 75 → BLOCK; fix if local to the
diff, otherwise escalate. minor ≥ 50 → NIT, report only. Critical-risk exception: data loss /
security / outage at 50 is BLOCK, marked `[please verify]`. A `CLAUDE.md` Non-negotiables violation
is always BLOCK and is never moved to acknowledged risks.

## Phase 0 — deep scan (once)

Run the **built-in** `/code-review` (unqualified; not the `code-review:code-review` marketplace
plugin, which needs a PR number) in report mode on the branch diff: no `--fix`, no `--comment`. If the
command asks for a PR number, it bound the wrong instance: skip Phase 0 with that reason. Never pass a
PR number.

Skip on a trivial diff (one file, < 50 LOC, refactor-only, no new public API) or `--skip-deep-scan`.

Effort `auto`, first match wins:

| Effort | When |
|---|---|
| max | a narrow security trigger (Phase D table), `risk_areas` ∈ {auth, payment, pii, data-migration}, or a DB migration |
| high | infra layer (network, storage, auth, DI), new public API, cross-module dependency change, or > 150 LOC / > 6 files (xhigh is not used: in practice it finds what high finds, at more tokens) |
| medium | anything else |

Keep only findings whose `failure_scenario` is a crash, wrong output, data loss, dropped guard or
broken caller. Discard cleanup / altitude findings (Phase B acts on them) and conventions findings
(Phase A owns them); dedupe correctness findings against Phase A (Phase A wins). Survivors enter
Round 1's fix loop. Not re-run in later rounds.

## Phase A — `reviewer`

Launch `v1rus-core:reviewer` with the task text, the context artifact path and the diff. It owns
plan conformance and the Non-negotiables rule, which `/code-review` does not; never skip it — if it
cannot launch, stop and escalate. When the caller passes an acceptance input (`requirements.md`), the
reviewer also checks each acceptance criterion with evidence; an unmet criterion is a BLOCK. A task with an `acceptance.json` passes none:
its criteria are judged after `finalize` by the `acceptance` skill, but the search for what broke nearby starts here: in round 1, in the same
message as the `reviewer`, launch the acceptors `v1rus-accept searches <slug>` names (not in the `milestone` profile), wait for all, then fix.

## Phase B — `/simplify`

Invoke `/simplify`; it applies fixes itself. Then `/check`. On FAIL, revert the simplify changes,
log `phase: B, reason: revert` and continue — a revert is not a BLOCK and does not consume a round.
Do not re-run it in the same round.

## Phase C — `pr-review-toolkit` (optional)

Soft dependency (marketplace `claude-plugins-official`). If its agents are not available, skip with
that reason. Otherwise run in parallel: `pr-review-toolkit:pr-test-analyzer`,
`pr-review-toolkit:silent-failure-hunter`, `pr-review-toolkit:type-design-analyzer`, and
`pr-review-toolkit:comment-analyzer` only when the diff adds or edits comments. Grade as above; a fix
that needs new test code goes to `test-writer`.

## Phase D — expert lenses (conditional, parallel)

Each fired lens is a separate `v1rus-core:expert-reviewer` call with `lens: <name>`, the diff and the
context artifact, plus a `## Required Output Format` asking for the `reviewer` rubric (numeric
confidence). No trigger → skip Phase D for the round.

| Lens | Fires when |
|---|---|
| architecture | new module or public API surface, cross-module dependency change, layering violation, build-script or plugin changes |
| security | `risk_areas` ∈ {auth, payment, pii, data-migration}, or the triggers below |
| performance | hot paths (rendering, query loops, batch jobs), N+1, large allocations, threading changes |
| product | UI surface (screens, copy, a11y, animation) or scope changes |

Security triggers (on `git diff -M`; path patterns match the new path, content patterns only added
lines):

| Tier | Pattern |
|---|---|
| narrow | path under `/auth/`, `/crypto/`, `/token/`, `/session/`; credential storage (`SharedPreferences`, `EncryptedSharedPreferences`, `Keychain`, `UserDefaults`, `KeyStore`, `localStorage`, `sessionStorage`, `document.cookie`); a new dependency line in any build manifest; DB migrations (`migrations/`, `*.sql`, Flyway / Liquibase / alembic / prisma schema); deserialization config (Jackson, Gson, `kotlinx.serialization`, `ObjectInputStream`, `XMLDecoder`, pickle) |
| broad | path under `/network/`, `/api/`, `/http/`, `/rpc/`, `/graphql/` |

≥ 1 narrow or ≥ 2 broad → full security lens. Exactly one broad → scoped prompt naming the surface
("audit the network layer for regressions only"). `--skip-security-review` disables both triggers.

**Coverage audit.** Looks only for critical behaviour without any test (*Which tests are worth writing*, `v1rus-workflow` skill). Fires when the test plan
(`docs/testplans/<slug>-test-plan.md`) declares TCs not implemented, the diff changes such behaviour without a test, or `--coverage-audit`. Skipped on a trivial diff,
`--skip-coverage-audit`, or when the module has no test infrastructure (then file a follow-up; never
skip silently). Run `test-writer` with a coverage-audit prompt (no UI or device tests): it
cross-references TCs and the critical behaviour of the diff against existing tests at any level, writes the missing ones, nothing for simple code, and
writes `.claude/tasks/<slug>/coverage-audit.md` with `Verdict: PASS | GAPS_RESOLVED | ESCALATE` and a table of both. The round's test run covers them. ESCALATE (no viable test after 3 attempts, or untestable) is a BLOCK.

## `/check` after the fixes of a phase

It builds and lints. Tests run once per round, after its last fix, and only those the round's fixes can affect; the whole suite is not run here
(*When tests run*, `v1rus-workflow` skill). Where a phase above says `/check`, this is meant.

On FAIL: one narrow repair attempt (code that passed `/check` once and broke means the fix was wrong).
Still failing → revert the fix; the finding stays BLOCK for the round. Never relabel a reverted
BLOCK as an acknowledged risk.

## Output

Receipts are plain files; the caller commits them (the `/feature` pipeline commits them with its
report). `.claude/tasks/<slug>/finalize.md` (or the profile's receipt): date, profile, rounds run, `Exit: PASS` or `Exit: ESCALATE` (the mission runner reads this line), a
tokens line per phase (`Phase A: 41k` — from the usage each subagent result reports; `n/a` when the
phase ran in this session), per round one line per
phase (Phase 0 effort and reason, verdicts, counts, fixes, skips with reasons, lenses fired, `/check`
result), then *Unresolved BLOCKs* (ESCALATE only: severity, confidence, category, finding, phase,
round, file:line), *Remaining findings* (WARN / NIT), *Acknowledged risks* (only what the user
accepted, plus skip flags), *Commits added*.

`.claude/tasks/<slug>/quality.md` — terse receipt read by the pipeline report; keep this shape:

```markdown
# Quality receipt: <slug>

Status: PASS | FAIL
Date: <date>
Escalate: <true — only on ESCALATE; omit otherwise>
Detail: .claude/tasks/<slug>/finalize.md
```

`Exit: ESCALATE` maps to `Status: FAIL` + `Escalate: true`. `Date:` is mandatory.

Chat (≤ 20 lines, never paste the tables): PASS → rounds run and fixes by category, next step
acceptance. ESCALATE → up to 5 BLOCKs, one line each, and one question: which to address first, or
accept the risk / return to implementation / re-scope.

## Scope

Quality of code related to the current diff only. Keep fixes inside the diff's files unless a finding
requires a sibling (a test, an extracted helper). No new features, re-scoping or redesign under
"cleanup". Escalate when BLOCKs survive `max-rounds`, a fix does not converge after one retry, or a
finding needs work beyond the diff.
