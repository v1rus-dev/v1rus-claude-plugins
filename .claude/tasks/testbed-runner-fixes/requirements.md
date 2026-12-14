# Requirements — testbed-runner-fixes

## Assumptions

- ASSUMPTION: work continues on the existing branch `feature/testbed-core-runner` — developer's decision — move the commits to a new branch.
- ASSUMPTION: `expected-deviation` is a complete alternative `expect` block plus `defect: <id>`; the oracle `expect` is checked first, then the deviation; a match means every check of the block passes; partial overlap is not a match — gap-check M1 — change the matching rule in §9 and the step evaluator.
- ASSUMPTION: a capture on a `known-defect` step runs against the deviation response; a capture that cannot be taken makes the step `fail` (`capture unavailable after known deviation`); a later use of an unset variable is `fail`, never an empty string — no silent continuation — relax to `unverified` if it proves too strict.
- ASSUMPTION: `expected-deviation` is rejected by `validate` on seed steps and on `include`d setup fragments' seeds — seeds must be clean — allow later if a real need appears.
- ASSUMPTION: verdict order `fail > error > unverified > known-defect > pass`; a scenario whose only deviations are `known-defect` steps is `pass` with `known_defects: [ids]` in `result.json`; exit code treats it as pass — keeps exit-code consumers unchanged — make `known-defect` a scenario verdict instead.
- ASSUMPTION: before a retry every wipeable `reset: none` component is wiped (not only those the scenario touched) and its dependents (`links`) restart and re-seed — the runner cannot know the touched set — narrow later with a per-scenario declaration.
- ASSUMPTION: wipeable = process source (data dir) or compose source whose services keep data only in anonymous volumes / tmpfs (read from `docker compose config`); a compose service with a named volume, a base or an external component is not wipeable → AC-5 — gap-check M2; the lab db (tmpfs) is wipeable — add an explicit `wipe` mode in the template later.
- ASSUMPTION: a wipe that fails at runtime is a testbed `error` that ends the run, like a failing `reset()` today — consistent with 1.0.0.
- ASSUMPTION: seeds run if and only if the component was started fresh or wiped in the same `reset()`; captured role variables survive a non-wipe restart — gap-check M4.
- ASSUMPTION: `retries` is an integer 0..5; with N > 1 the retry loop stops at the first non-`fail` attempt, `flaky` when an attempt after the first passes, the 1.0.0 "retry errored" rule kept; `attempts[]` holds every attempt — generalises `combine_retry`.
- ASSUMPTION: PostgreSQL `sql` surface template keys: `{"type": "sql", "engine": "postgres", "service": <compose service>, "database": ..., "user": ...}`, all required for `engine: postgres` (no guessed defaults); no password key (psql inside the container uses local trust/peer as the image allows; a password, when needed, comes from the service's own environment) — gap-check M5 — add `password-env` later.
- ASSUMPTION: parameters keep the existing `params` list of the `sql` step; the postgres driver binds them as psql variables (`-v pN=...`, SQL uses `:'pN'`), passed without a shell; the SQL text and values are sent on stdin, never argv — same as the lab `pgq`, no `ps` exposure.
- ASSUMPTION: read-only enforcement = `PGOPTIONS=-c default_transaction_read_only=on` + `BEGIN READ ONLY; <one statement>; ROLLBACK` + rejecting input with more than one statement; `sql.exec` is rejected by `validate` for `engine: postgres`; `sql.wait` is supported — gap-check M5.
- ASSUMPTION: postgres results are fetched as JSON (`json_agg(row_to_json(...))`) so integers, booleans and NULL compare as with SQLite; default query timeout 10s, row cap 1000 — gap-check M5.
- ASSUMPTION: a postgres query against a stopped or unreachable service is a testbed `error`, not a `fail`; `ready.sql` polls until the timeout like other ready probes.
- ASSUMPTION: JSON operators — `count` (object members / list items), `keys` (exact set, order ignored), `type` (`string|number|integer|boolean|null|object|array`), `length` (string in code points / list); value is an integer or `{"gte": n, "lte": n}` for `count`/`length`; still exactly one operator per entry; a missing path fails with `path missing` — gap-check m2.
- ASSUMPTION: empty body = zero length after trimming whitespace — gap-check m3.
- ASSUMPTION: `covers` id pattern `^[A-Z][A-Z0-9]*(-[A-Z0-9]+)*-\d+$`, shared with oracle ids — gap-check m4.
- ASSUMPTION: oracle file is JSON next to `testbed.json`, named by `"oracle": "oracle.json"`: `{"schema": 1, "items": {"<id>": {"status": "testable"|"untestable", "note": ""}}}`; a covered `untestable` id is a `validate` warning; coverage is reported static (all scenarios of the template) and executed (covered by passed, by `known-defect`, by failed/not reached, counted apart) — gap-check M6.
- ASSUMPTION: redaction patterns are named `{"name": "jwt", "regex": "..."}` in `testbed.json` `redact`; `validate` rejects an invalid regex, one that matches the empty string, one longer than 200 characters; the template author is trusted against pathological regexes (documented); replacement `[REDACTED:pattern:<name>]`; checks see raw values, only evidence and reports are redacted — gap-check M7.
- ASSUMPTION: values of JSON keys named `token` (case-insensitive, any depth) are redacted by default in evidence — an accepted visible change for 1.0.0 templates (verdicts unchanged) — opt out with `"redact-token-fields": false`.
- ASSUMPTION: the failed-check body excerpt is at most 500 characters, redacted by the same pass, `…[truncated]` marker, `[binary N bytes]` for non-UTF-8, only for `http` `status`/`json` failures — gap-check m5.
- ASSUMPTION: the lab's `defect-known` tag stays a lab convention; the runner does not read tags for deviations.
- ASSUMPTION: the lab uses `--retries 0` or keeps the default per run; the runner default stays 1 (1.0.0 behaviour) — developer's decision.

## Decisions

- DECISION: PostgreSQL through `psql` inside the compose service, not a Python driver — no new dependency, runner stays stdlib-only (Python 3.9) — alternatives: psycopg (dependency gate, install burden) — reverse: add an engine later.
- DECISION: a component that cannot be wiped gets no retry (attempt-1 verdict + `unclean-retry`), rather than a marked dirty retry — developer's decision.
- DECISION: v1rus-core minor bump, `RUNNER_VERSION` 1.1.0; all new keys optional; 1.0.0 templates validate unchanged and give the same verdicts, except the intended RI-12 change: a failed scenario on a `reset: none` component now retries on a wiped component, or is not retried (`unclean-retry`) when the component cannot be wiped — listed as a visible change in the release notes.
- DECISION: m054 is not made killable by adding steps to frozen scenarios (that would tune the suite to a known mutant); AC-28 is shown on m057 — orchestrator, 2026-12-14.
- DECISION: a `null` parameter is bound to postgres as the text `null`, as the 1.0.0 cli/pgq path did — red-team gap 3.

## Goal

Ship `v1rus-testbed` 1.1.0: fix the runner issues the agent spike found (`~/projects/testbed-lab/findings/REPORT.md`,
`findings/runner-issues.md`), in the report's priority order, so that a scenario that hits a known defect still
measures, a retry is clean and cheap, database and JSON effect checks are first class, and oracle coverage is
reported by the runner itself.

Sources: REPORT.md §Рекомендации 1–4, 6; runner-issues.md RI-1, RI-2, RI-4, RI-9, RI-10, RI-12..RI-16;
runner `plugins/v1rus-core/scripts/v1rus-testbed` 1.0.0 (`combine_retry` ~5310, run loop ~5405, `reset_plan` ~3315,
`run_seeds` ~3389, `SqlSurface` ~4293, json expect ~3690, `COVERS_RX` 95); design `docs/design/system-testing.md` §9–§10;
lab consumer `~/projects/testbed-lab/.claude/testbeds/conduit/` (compose db on tmpfs, `tools/pgq`).

## Acceptance criteria

### Known deviation per step (report recommendation 1)
- **AC-1** — A step may declare `expected-deviation: {defect: <id>, expect: {...}}`. When the oracle `expect` fails and every check of the deviation block passes, the step verdict is `known-defect` and the scenario continues with the next step.
- **AC-2** — Neither block passes → step `fail`, the message reports the oracle mismatch with the deviation mismatch as a second line. The oracle block passes → step `pass` with the note `deviation no longer observed` in `result.json` and `report.md`.
- **AC-3** — `known-defect` steps never trigger a retry; a later real failure in the same scenario fails it and retries as usual. A scenario with only `known-defect` deviations is `pass` with `known_defects` listed in `result.json` and `report.md`; the exit code treats it as pass.
- **AC-4** — Captures on a `known-defect` step are taken from the deviation response; a capture that cannot be taken fails the step; a later step using an unset variable fails with a clear message.
- **AC-5** — `validate` rejects `expected-deviation` on a seed step, a deviation block without `defect`, and a deviation block on a step without `expect`.
- **AC-6** — A step after a `known-defect` step that fails (e.g. a mutated effect) fails the scenario (the measurement case).

### Clean retry (RI-12, RI-13, RI-16)
- **AC-7** — Before a retry every wipeable `reset: none` component is wiped and re-seeded, and its dependents restart and re-seed, so the second attempt starts from the state of the first.
- **AC-8** — A `reset: none` component that is not wipeable (named-volume compose service, base, external) gets no retry: one attempt in `attempts[]`, verdict `fail`, `retry: "skipped"`, reason `unclean-retry: <component> cannot be wiped` in `result.json` and `report.md`.
- **AC-9** — A wipe that fails at runtime is a testbed `error` that ends the run.
- **AC-10** — Seeds run only on a fresh start or after a wipe in the same reset; a `kill`/`restart` (or a reset restart without a wipe) followed by more steps does not re-run seeds (seed run count unchanged) and keeps captured role variables.
- **AC-11** — `retries` (0..5) in `testbed.json` and `run --retries N` (command line wins); default 1 = 1.0.0 behaviour; `--retries 0` runs each scenario once; N > 1 stops at the first non-`fail` attempt.

### PostgreSQL `sql` surface (RI-1)
- **AC-12** — A `sql` surface with `engine: postgres`, `service`, `database`, `user` runs `query` and `wait` through `psql` inside that compose service; `expect` behaves as with SQLite (integers, booleans, NULL compare equal across engines).
- **AC-13** — Parameters are bound as psql variables and sent with the SQL on stdin; a value containing `'`, `;`, a newline or `:'x'` is data, never executed; no value appears in argv.
- **AC-14** — Writes are impossible: `INSERT`, `DROP`, multi-statement input and `SET TRANSACTION READ WRITE; INSERT` fail with a clear message; `validate` rejects `exec` for `engine: postgres` and missing required keys.
- **AC-15** — `ready.sql` works with a postgres surface (polls until its timeout); a query on a stopped service is a testbed `error`; queries have a timeout (default 10s) and a row cap.
- **AC-16** — The runner imports only the standard library.

### JSON expectations (RI-10, RI-15)
- **AC-17** — `expect.json` supports `count`, `keys`, `type`, `length` with the semantics in the assumptions; `validate` rejects bad arguments (negative numbers, unknown type names, two operators in one entry).
- **AC-18** — An empty body is a missing document: `exists: false` passes, every other operator fails with a clear message; a non-empty non-JSON body still fails with `body is not JSON`.

### Oracle traceability (RI-2, RI-4)
- **AC-19** — `covers` accepts ids with any number of parts (`OR-ART-01`); `AC-`, `-3`, `ac-1`, `OR--01`, a trailing dash are still rejected.
- **AC-20** — `"oracle": "<file>"` in `testbed.json` names a JSON oracle; `validate` rejects a missing or malformed file, an unknown status, a malformed id, and a `covers` id that is not in the oracle; warns on a covered `untestable` id.
- **AC-21** — With an oracle, `validate` prints and `report.md` / `result.json` carry a coverage section: static (uncovered ids over all scenarios) and executed (covered by passed / by `known-defect` / by failed or not reached), `untestable` counted apart. Without an oracle, no section.

### Redaction and triage (RI-14, RI-9)
- **AC-22** — Named `redact` patterns in `testbed.json` are applied to all evidence and reports (`[REDACTED:pattern:<name>]`); `validate` rejects invalid, empty-matching or over-long patterns; checks still see raw values.
- **AC-23** — Values of JSON keys named `token` (any case, any depth) are redacted in evidence by default; `"redact-token-fields": false` turns it off.
- **AC-24** — For a failed `http` `status`/`json` check, `report.md` shows a redacted body excerpt of at most 500 characters with a truncation marker.

### Release and acceptance
- **AC-25** — `RUNNER_VERSION` 1.1.0, `v1rus-core` minor bump; `docs/design/system-testing.md` §9/§10 and the runner's `--help` describe every new key and verdict; the `sql` docs use `${instance.id}`.
- **AC-26** — All 1.0.0 tests pass; every AC-1..AC-24 has an automated test; the default suite stays green without Docker; docker tests (`V1RUS_TESTBED_DOCKER_TESTS=1`) cover AC-7..AC-10 and AC-12..AC-15 against a real compose PostgreSQL.
- **AC-27** — (manual, evidence in the task folder) A live run of the lab conduit testbed with this branch's runner, on the new local lab branch `spike/runner-1.1` (from `spike/testbed-agent` at `f00ef57`, no remote; `spike/testbed-agent` untouched): the `pgq` checks replaced by the `sql` surface; baseline = the clean-run verdicts in `findings/suite-log.md`; differences listed and explained.
- **AC-28** — (manual, same branch and evidence) `defect-known` scenarios on the article-delete path are converted to `expected-deviation` (no new steps added to frozen scenarios); on the clean build they end `pass` with `known_defects`, and replayed against mutant `m057` they fail — a kill the 1.0.0 suite missed. `m054` is replayed and recorded as surviving: no frozen scenario deletes a favorited article, so it needs a suite change (report recommendation 5), proposed in the evidence.

## Affected

- `plugins/v1rus-core/scripts/v1rus-testbed`
- `tests/test_testbed.py`, `tests/testbed_demo/*`
- `docs/design/system-testing.md` §9, §10
- `plugins/v1rus-core/.claude-plugin/plugin.json`
- lab repo (AC-27/AC-28 only, local branch `spike/runner-1.1`): `.claude/testbeds/conduit/testbed.json`, scenarios using `pgq`

## Out of scope

RI-3, RI-5, RI-6, RI-7, RI-8, RI-11, RI-17, RI-18; tester / test-reviewer agents and skill; the strategy.md
state-matrix rule; re-measuring mutant recall; merging into main; a PR.

Not checked: tracker, design, monitoring — none connected for this repo.

## Interview (2026-12-14)

- Lab edits: new local branch `spike/runner-1.1` in the lab — developer.
- Convert 2 defect-known scenarios + replay m054/m057 — developer.
- Mission mode: developer asked to see the plan first; asked after planning.
- Assumptions: OK — developer.

<!-- CHECKPOINT: requirements DONE @ 2026-12-14 -->
