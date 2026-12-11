# testbed-core-runner — report

## Assumptions and decisions

From `requirements.md` (full text there):
- ASSUMPTION: `reset` is per component (`restart` | `none`); `reseed`/`snapshot` rejected by validate in this runner version.
- ASSUMPTION: seeds are lists of ordinary steps (component seed after ready, role seed as that role); no capture in seeds except role captures.
- ASSUMPTION: a role is an identity over a shared component; `${actor.x}`, `${role.r.x}`.
- ASSUMPTION: retry rules — retry pass/unverified → that verdict + flaky; retry fail → fail; retry error → fail "retry errored".
- ASSUMPTION: secrets shorter than 4 characters are not redacted (manifest warning).
- ASSUMPTION: raw component logs inside a live instance dir are not redacted (git-ignored, removed on `down`); every excerpt in evidence and every printed line is.
- ASSUMPTION: Python 3.9 compatibility checked by `ast.parse(feature_version=(3,9))` + an API grep test; no python3.9 binary locally.
- ASSUMPTION: Docker tests opt-in via `V1RUS_TESTBED_DOCKER_TESTS=1`.
- DECISION: own manifest and scenario format; `compose` source in this slice; agent spike right after slice 1 (developer's choice).
- DECISION: the CLI (`validate`, `up`, `status`, `down`, `run`, flags, exit codes 0–4) is a new public contract.
- DECISION: no new dependencies — stdlib only; Docker/Compose are external tools used only by `compose`.

Made during the run:
- DECISION: `Interrupts.ignore_after_interrupt` — after an interrupt the script entry ignores further SIGINT/SIGTERM so a held Ctrl-C cannot turn exit 2 into -SIGINT (found by test-writer).
- DECISION: settle is an upper bound; the runner waits for log quiet (20 ms polls) instead of a fixed sleep. AC-17 and plan S14 wording updated.
- DECISION: compose liveness (`docker compose ps`) is checked only after a failed step, not before every step.
- DECISION: placeholder-in-inline-code checks (`sh -c`, `python -c`, `node -e`, …, shell arithmetic, `eval`, `[[ ]]` arithmetic) are a guard against natural mistakes, not against an adversarial author. `awk`, `psql -c`, `sqlite3 db "sql"`, `jq` are not checked — documented in the S-1 docstring.
- DECISION: secrets-guard blocks everything under `.claude/testbeds/.instances/<id>/` except `data/`; also wired for Grep and Glob. Side effect: a Bash command that merely mentions such a path (e.g. in a commit message) is blocked.
- Not adopted: keeping passed-step evidence in memory (performance review item 4) — small gain, larger change.

Not verified: real Python 3.9 interpreter (syntax/API checks only); macOS (start-time and case-insensitive paths reasoned from code, not run).
Not checked: `NotebookEdit` passes `notebook_path`, which secrets-guard does not read — pre-existing, outside this task; worth a separate fix.

## For the user

`plugins/v1rus-core/scripts/v1rus-testbed` — a stdlib Python runner for testbeds: an agent writes a template (`.claude/testbeds/<name>/testbed.json`) and JSON scenarios; the runner brings up an isolated instance (own ports, data, logs), runs scenarios on one timeline with parallel lanes and include fragments, and writes verdicts and evidence.

- Commands: `validate`, `up`, `status`, `down`, `run`.
- Sources: `process`, `compose` (`docker compose -p <instance>`), `external` (URL via `${env:}`).
- Surfaces: `http`, `cli`, `files`, `logs`, `sql` (SQLite); GUI surfaces resolve to `unverified` until drivers arrive (slice 2).
- Verdicts pass / fail / unverified / error; exit 1 FAIL > 2 ERROR > 3 PARTIAL > 0 PASS, 4 INVALID; one retry, flaky ledger; invariants (5xx fails, log errors are suspects); secret redaction everywhere; `result.json`, `report.md`, evidence under `.claude/testbeds/runs/` (git-ignored).

Try it: `tests/testbed_demo/README.md` (demo chat service with two roles; templates `chat`, `chat-external`, `chat-never-ready`, `chat-compose`).

## Technical

Files:
- new `plugins/v1rus-core/scripts/v1rus-testbed` (~6170 lines), `tests/test_testbed.py` (~2770 lines), `tests/testbed_demo/**`;
- changed `plugins/v1rus-core/hooks/secrets-guard.py`, `plugins/v1rus-core/hooks/hooks.json` (matcher + Grep|Glob), `tests/test_git_guard.py`, `plugins/v1rus-core/README.md`, `docs/CONVENTIONS.md`, root `CLAUDE.md`, `plugins/v1rus-core/.claude-plugin/plugin.json` (6.6.0 → 6.8.0);
- design `docs/design/system-testing.md`: test design for the tester, seeded-bug spike metric, assertions only from tier 2+, second look at serious fails (QA feedback + critic pass).

Deviations from the plan:
- HTTP surface and seeds landed in P2 (needed by `up`); a port registry file `.instances/ports.json`; additive `order` key in `instance.json`; extra additive result/manifest fields (`reason`, `flaky_earlier`, `suspects`, `testbed_error.during`, `resets`, `notes`).
- No separate expanded step tree (`Planned`): steps unfold at run time.
- Runner is ~6170 lines versus the 3200–4000 estimate (validation alone ~1000).
- Commits: more than the three planned. The review fixes are separate commits instead of being amended into `feat`, because a design-doc commit sits between them; each plugin change carries its own version bump (6.7.0 → 6.7.1 → 6.8.0) as the pre-commit check requires.

## Verification

Complexity 9 (critical band), tier T2.
- Development in three implementer chunks (P1–P2, P3–P4, P5–P7); test-writer completed the suite against test-plan.md and found one real bug (late SIGINT), fixed.
- Verifier: PASS (291 tests, docker suite, check-plugins, strict validate, py3.9 ast).
- Review round 1: reviewer (1 critical, 4 minor), expert-reviewer security (6 medium, 3 low), expert-reviewer performance (2 major, 6 minor) — 21 fixed, 1 deliberately skipped.
- Review round 2 (security re-review of the fixes): 3 major, 3 minor + 1 product note — all fixed.
- Final: `python3 -m unittest discover -s tests` 325 OK (2 skipped: docker); with `V1RUS_TESTBED_DOCKER_TESTS=1` `tests.test_testbed` 145 OK; `check-plugins --all` 0 errors (96 pre-existing description warnings); `claude plugin validate plugins/v1rus-core --strict` ok.
- Accepted risk: the inline-code checks are a deny-list for natural forms; a deliberately obfuscated scenario can still pass a substituted value into an interpreter. Templates and scenarios are code under the trust model.
- Not run: a third security pass after round 2 (fixes were narrow and each has a regression test).

## Agent bindings

All core agents (implementer, test-writer, verifier, reviewer, expert-reviewer, challenger); no stack profile — conventions from `CLAUDE.md`, `docs/CONVENTIONS.md`, `scripts/v1rus-mission`, `tests/test_mission.py`. Finalize ran as parallel reviewer + expert-reviewer lenses (security, performance) with a fix round and a security re-review, not the full `finalize` skill loop.

Next: agent spike on a real project (project to be chosen by the developer).
