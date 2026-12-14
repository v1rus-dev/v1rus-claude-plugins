# Test plan — testbed-runner-fixes

Revision 2 (2026-12-14): security and red-team findings folded in; step ids follow architecture-plan rev 2 (S1–S12).

## Band: critical (score 9)

No stack profile was available. Location, framework and naming follow the existing suite:
`/home/yegor/develop/v1rus-claude-plugins/tests/test_testbed.py` (stdlib `unittest`, the runner loaded as `tb` by
`load_runner()`), fixtures in `/home/yegor/develop/v1rus-claude-plugins/tests/testbed_demo/`, one `TestXxx` class per
area, `test_snake_case` methods, and a trailing `# <TC-ID> (AC-n)` comment per test. Docker tests are gated by
`@unittest.skipUnless(os.environ.get("V1RUS_TESTBED_DOCKER_TESTS") == "1", ...)`.

Doubles:
- the real demo service `chat.py`;
- the fake `docker` script `FAKE_DOCKER`, extended;
- a `docker` PATH shim that delegates to the real docker except for an injected failure (RTD-04);
- `mock.patch.dict` only for `os.environ` and `tb.DEFAULTS` (in-process runs).

Timing thresholds use `SLOW`.

Commands: `python3 -m unittest tests.test_testbed` (default, no Docker; green after every step),
`V1RUS_TESTBED_DOCKER_TESTS=1 python3 -m unittest tests.test_testbed.TestPostgresDocker tests.test_testbed.TestRetryDocker tests.test_testbed.TestComposeDocker`,
`python3 scripts/check-plugins.py --all`.

## Scope (in / out)

In:
- every behaviour of AC-1..AC-24, automated;
- the AC-26 Docker list (AC-7..AC-10, AC-12..AC-15) on real compose PostgreSQL, in S5, right after the engine;
- AC-25 release checks;
- backward compatibility: the 145 existing tests unchanged and green; the 1.0.0 demo templates validate and keep
  their verdicts, apart from the intended RI-12 change, which is pinned by its own tests.

AC-27/AC-28 are manual live checks with evidence (S11/S12).

Out:
- RI-3, RI-5..RI-8, RI-11, RI-17, RI-18;
- GUI;
- benchmarks;
- the lab `measure.py`.

## Units under test

### TestDeviationValidate (S1, AC-5) (location: tests/test_testbed.py)
- case DEV-V1: `expected-deviation` in a role seed → exit 4, `is not allowed in a seed`.
- case DEV-V2: in a component seed → exit 4.
- case DEV-V3: block without `defect` → exit 4, `expected-deviation.defect: required`.
- case DEV-V4: step without its own `expect` → exit 4, `needs the step's own expect`.
- case DEV-V5: on a `files`/`logs`/`kill` step → exit 4, `supported on http, cli and sql steps`.
- case DEV-V6: deviation `expect` key unknown to the surface (`exit` on http) → exit 4, path
  `steps.0.expected-deviation.expect.exit`.
- case DEV-V7: deviation sql `query` with `${x}` → `SQL text must not contain`.
- edge DEV-V8: undefined `${nope}` inside the block → `undefined variable ${nope}`.
- edge DEV-V9: valid deviation inside an `include`d fragment and in a parallel lane → OK.
- fakes: reuse `DemoProject.write_scenario` / `edit_template`.

### TestDeviationUnits (S1/S2)
- case DEV-U1 (S2): `scenario_verdict(["pass", "known-defect"]) == "pass"`; `["known-defect", "unverified"]` →
  `unverified`; `["known-defect", "fail"]` → `fail`.
- case DEV-U2 (S2): `run_exit(["pass"])` → 0 for a pass with known defects.
- case DEV-U3 (S2, AC-4, A-P4): `ScenarioRun` with `uncaptured = {"x": ("step.1", "D-1")}` → a step using `${x}` is
  `fail`, `${x} is unset: step step.1 (known defect D-1) did not capture it`; an unrelated undefined name stays
  `error`.
- case DEV-U4 (S1): `HttpSurface.judge` on a stored observation equals `http_expect` on the same input; the cli and
  sql `judge` likewise.

### TestDeviationRun (S2, AC-1..AC-4, AC-6)
- case DEV-R1 (AC-1, AC-3): `/health` oracle `status: 204`, deviation `{defect: "D-1", expect: {status: 200}}`, then
  a passing step:
  - scenario `pass`, exit 0;
  - step `known-defect`, reason starts `known defect D-1: status: expected 204, got 200`;
  - `known_defects == ["D-1"]`;
  - exactly one attempt.
- case DEV-R2 (AC-2): neither matches → `fail`; the reason's second line is `deviation D-1: status: expected 201,
  got 200`; `report.md` shows both lines as separate bullets.
- case DEV-R3 (AC-2): the oracle passes → `pass`, `deviation_gone: "D-1"`, reason `deviation no longer observed
  (D-1)`, a line under `## Known defects`.
- case DEV-R4 (AC-4): `/login` oracle `status: 201`, deviation `status: 200`, `capture: {tok: json:token}` →
  `known-defect`; the next step uses `${tok}` and passes.
- case DEV-R5 (AC-4): same with capture `json:nope` → `fail`, `capture nope unavailable after known deviation D-1`;
  later steps `not reached`.
- case DEV-R6 (AC-6, AC-3): step 1 `known-defect`, step 2 a SQLite `count` that fails → scenario `fail`, 2 attempts,
  exit 1.
- case DEV-R7: cli oracle `exit: 0`, deviation `exit: 3` → `known-defect`; a cli timeout with a deviation → plain
  `fail`.
- case DEV-R8: SQLite deviation with its own `query` runs it; the step's `exec` ran once (row count checked).
- edge DEV-R9 (A-P3): log `Traceback` with `log_errors_fail: true` on a known-defect step → stays `known-defect`,
  the line is a suspect.
- edge DEV-R10 (A-P3): `/boom` 500, oracle `status: 200`, deviation `status: 500` → `known-defect`, no 5xx
  invariant fail.

### TestVerdicts (extended, S3)
- case VER-02: `combine_attempts`:
  - `["fail", "fail", "pass"]` → `("pass", True, "")`;
  - `["fail", "error"]` → `("fail", False, "retry errored")`;
  - `["fail"]` → `("fail", False, "")`;
  - `["fail"] * 3` → `("fail", False, "")`.
  `combine_retry` gives the 1.0.0 answers unchanged.

### TestRetryCount (S3, AC-11)
- case RTY-01: no `retries` in the template → 2 attempts on a failing scenario.
- case RTY-02: `--retries 0` → 1 attempt, `fail`, exit 1.
- case RTY-03: template `retries: 3`, cli step `test ${attempt} -ge 3` → 3 attempts, `pass` flaky, stops at the first
  non-fail.
- case RTY-04: template 3 + `--retries 1` → 2 attempts (command line wins).
- edge RTY-05: template `retries` of `6`, `-1`, `true` or `"2"` → validate exit 4. `--retries 9` or `-1` → exit 4,
  with no instance and no runs dir created.
- edge RTY-06: an erroring attempt after a fail → loop stops, `fail`, `retry errored`.

### TestAttemptShape (S3, red-team gap 14)
- case ATT-01: retries 3, attempt 1 `fail` with a known-defect step, attempt 2 `fail`, attempt 3 `pass` with a
  different known defect → `attempts` has 3 entries in order; `known_defects`/`deviations_gone` come from attempt 3;
  `flaky` true; the ledger has one entry with attempt 1's reason (`mark_flaky` for 3+ attempts).
- case ATT-02: SIGINT during attempt 2 → `fail`, reason `retry interrupted` (1.0.0 rule kept).
- case ATT-03: `result.json` `retries` = the effective value (template, CLI, default).

### TestCleanRetry (S3, AC-7, AC-8)
- case CLR-01 (AC-7): `chat` backend `reset: none`; the scenario inserts a message, checks `count == 1` and fails only
  on attempt 1 → attempt 2 also sees `count == 1`; the reset trace has `wipe backend`, `seed backend`; `pass` flaky.
- case CLR-02 (AC-7, A-P7): worker with `links: [backend]` and a seed → on the retry `seed worker` follows
  `start worker`.
- case CLR-03 (AC-8): `chat-external` with `reset: none` and a failing scenario →
  - 1 attempt, `fail`, `retry: "skipped"`;
  - reason `unclean-retry: backend cannot be wiped (external source)` in `result.json` and `report.md`.
- edge CLR-04 (A-P5): `chat-external` without `reset` → retry attempted (1.0.0).
- edge CLR-05: between scenarios a `reset: none` component is not wiped.
- edge CLR-06 (RI-12 visible change pinned): a `reset: none` scenario that passed on a dirty retry in 1.0.0 (state
  from attempt 1 makes attempt 2 pass) now ends `fail`.

### TestSeedDiscipline (S3, AC-10)
- case SED-01: backend `reset: none` with a cli seed appending to `scratch/seeds.log`; scenario 1 ends with `kill
  backend` → the reset before scenario 2 restarts it without a wipe:
  - the line count is unchanged;
  - there is no `seed backend` in the trace;
  - scenario 2 passes.
- case SED-02: `kill` + `restart` steps, then a step using a role variable captured by an earlier `include … as
  alice` → passes; the seed count is unchanged.
- edge SED-03: a `reset: restart` component still re-seeds on every reset (`TestResetRetry` trace unchanged).

### TestWipeableFake (S3, AC-8, AC-9; `ComposeFakeCase`)
- case WIP-01: named volume → `unclean-retry: backend cannot be wiped (named volume data on service chat)`.
- case WIP-02: anonymous volume + `tmpfs` + read-only bind → retry; the fake log shows `rm -s -f -v chat` before the
  second `up -d chat`.
- case WIP-03: read-write bind → not wipeable.
- case WIP-04 (AC-9): `DOCKER_FAKE_FAIL=rm` → `testbed_error {during: reset, stage: wipe, component: backend}`, exit
  2, the rest `not reached`, the instance torn down.
- edge WIP-05: `config` exits 1 → `docker compose config failed`; `config` runs at most once per run (cache shared
  with `check_published`).
- edge WIP-06: an unexpected `volumes` shape (a string entry, unknown type) → not wipeable.
- fakes: `FAKE_DOCKER` + `DOCKER_FAKE_VOLUMES`, `DOCKER_FAKE_FAIL`.

### TestPgUnits (S4, AC-13, AC-14)
- case PGU-01 `psql_quote`:
  - inputs: `a'b`, `x; drop table t;`, `l1\nl2`, CR, TAB, `:'x'`, a backslash, `\x01`, DEL;
  - each gives the exact literal (`\'`, `\\`, `\n`, `\r`, `\t`, `\x01`, `\x7f`);
  - NUL and a lone surrogate → `PgError`.
- case PGU-02 `pg_bind`:
  - `[1, true, "s", {"a": 1}, null]` → `p1..p5` = `1`, `true`, `s`, `{"a": 1}`, `null` (DECISION: null → text);
  - dict keys bind by name;
  - `Bad-Name` → error.
- case PGU-03 `pg_lex` accepts:
  - `select 1;` (the trailing `;` is stripped);
  - `select 1; -- c`;
  - `select ';'`;
  - `select $$a;b$$`;
  - `select $t$x$t$`;
  - `select 'it''s'`;
  - `select "a;b" from t`;
  - `select 1::int`;
  - `select :'p1'` with `p1` bound;
  - `select /* a /* b */ ; */ 1`;
  - `select U&'d\0061t'`: rejected, because of the backslash.
- case PGU-04 `pg_lex` rejects:
  - `select 1; select 2`;
  - `select 1 /* x */ ; delete from t`;
  - `select 'unterminated`;
  - `select $$x`;
  - `/* open`;
  - `select 1 \! id`;
  - `select :p1`;
  - `select :"p1"`;
  - `select :{?p1}`;
  - `select :'nope'` (not bound);
  - `SET TRANSACTION READ WRITE; INSERT …`.
- case PGU-05 `pg_script`:
  - bind mode: `:'p1'` becomes `$1`, the statement ends `\bind '…' \g`, no `\set` lines;
  - `\set` mode: one `\set` per bind;
  - both modes: `BEGIN READ ONLY;`, `ROLLBACK;`, `LIMIT 1001`, no bind value outside its quoted argument.
- case PGU-06 `pg_parse`:
  - types: int, bool, null and a nested object are kept;
  - duplicate columns keep both;
  - `[]` → `([], [])`;
  - `""`, `"x"`, two JSON documents, or a 10 000-deep nesting → `PgError` (never zero rows).

### TestPgValidate (S4, AC-12, AC-14)
- case PGV-01: missing `service`/`database`/`user`, a `path` present, a process component → one error each.
- case PGV-02: `exec` on a postgres surface → error.
- case PGV-03: `service` `a b` / not in the component's services → error; `database` `x;y`, `user` `"u"` → error.
- case PGV-04: `ready.sql` on postgres OK; a `ready.sql` that fails the lexer → error.
- case PGV-05: a query with a backslash or an inner `;`, or `:'p9'` with only one param → error, in the oracle and in
  the deviation.
- case PGV-06: unknown `engine` → error; the SQLite demo still validates OK.

### TestPgFake (S4, AC-12, AC-13, AC-15; `ComposeFakeCase`)
- case PGF-01 (AC-13): params `["it's; drop", "l1\nl2", ":'x'"]`:
  - no value appears in any logged argv (both modes; the fake answers `psql --version` from
    `DOCKER_FAKE_PSQL_VERSION` 18 / 15);
  - values only in stdin;
  - `equals` compares int/bool/null like SQLite;
  - argv carries `PGAPPNAME` and `PGOPTIONS` with the timeouts.
- case PGF-02 (AC-15): `ready.sql` with the first 3 psql calls failing → ready; always failing → `TestbedError` stage
  `ready` within the ready timeout.
- case PGF-03 (AC-15): fake exit 1 + `service "postgres" is not running` → `error`, reason starts `postgres:`.
- case PGF-04 (AC-15):
  - 1001 rows → row-cap `error`;
  - the fake answers instantly with `ERROR:  canceling statement due to statement timeout` → `error` `query timed
    out` (no real wait);
  - subprocess-timeout path: in-process run with `tb.DEFAULTS` patched (`pg_grace` 0.2 s), the fake sleeping 2 s →
    `error` within 5 s × `SLOW`, and a second `exec` with `pg_terminate_backend` is logged.
- case PGF-05: `wait` polls until the fake answer changes.
- case PGF-06: stdout over the cap → `error`; empty stdout with exit 0 → `error` (`unexpected psql output`).
- edge PGF-07: evidence `sql.json` has `engine`, `service`, query and params (a secret param redacted), no script
  text; only the first `ERROR:` line appears in the reason.

### TestPostgresDocker (S5, real; fixture `chat-pg`)
- case PGD-01 (AC-12):
  - `equals` int (`count(*)`), bool (`flag`), NULL (`maybe` → `equals: null`);
  - `rows` with dict rows;
  - capture `0.id`, then reuse it;
  - zero rows → `empty: true` passes, and a capture on zero rows fails.
- case PGD-02 (AC-13): params `it's`, `a; drop table notes; --`, `l1\nl2`, `:'p1'`, `\! id`, `1 OR 1=1` → `select
  :'p1'` returns each value unchanged; `notes` intact. During a `pg_sleep(2)` query, `ps -eo args` shows no param
  value.
- case PGD-03 (AC-14): `insert …`, `drop table notes`, `select 1; delete from notes`, `SET TRANSACTION READ WRITE;
  INSERT …`, `with d as (delete from notes returning *) select * from d` → each `error` with a clear message;
  `notes` count unchanged (read through the cli writer).
- case PGD-04 (AC-15):
  - `ready.sql` passes at `up`;
  - after `kill db`, a sql step → `error`, reason starts `postgres:` (the docker text itself is not pinned);
  - `select pg_sleep(5)` with step `timeout: 1s` → `error` `query timed out`;
  - `generate_series(1, 1001)` → row-cap `error`.
- case PGD-05 (security parity table): every PGU-03/PGU-04 input run against real psql in bind mode (image default)
  and forced `\set` mode (a template knob for tests only is **not** added: the test patches
  `tb.SqlSurface.psql_version` in an in-process run) → the accept/reject outcome equals the lexer's.
- case PGD-06: `null` param → `select :'p1' = 'null'` is true.

### TestRetryDocker (S5, real; fixture `chat-pg`)
- case RTD-01 (AC-7): the cli writer inserts a row, the check expects `count == 2` (init row + 1), attempt 1 fails →
  attempt 2 again sees `count == 2` (tmpfs wiped); the trace has `wipe db`, `start db`, `start backend`, `seed
  backend`; `pass` flaky.
- case RTD-02 (AC-10): `kill db` + `restart db` steps, then sql steps → `seeds.log` unchanged; the next scenario after
  a non-retry reset → unchanged.
- case RTD-04 (AC-9, real Docker): a `docker` PATH shim delegates to the real docker but exits 1 on `compose … rm` →
  `testbed_error {during: reset, stage: wipe}`, exit 2, the compose project removed afterwards (`docker compose ls`).
- case RTD-05 (AC-8, in `TestComposeDocker`): `chat-compose` (named volume) with `reset: none` and a failing scenario
  → 1 attempt, `unclean-retry: backend cannot be wiped (named volume data on service chat)`.

### TestJsonOperators (S6, AC-17, AC-18)
- case JSN-01: `count` on an object (5) and a list; `{gte: 1, lte: 3}` in and out of range.
- case JSN-02: `keys` exact set, order ignored; an extra and a missing key named in the problem.
- case JSN-03: each `type`: `true` is boolean only; `1.0` is number; `1` is integer and number.
- case JSN-04: `length("héllo") == 5`; a list; on an object → problem.
- case JSN-05: missing path → `json a.b: path missing`.
- case JSN-06 (AC-18): `b""` and `b"  \n"`:
  - `exists: false` passes;
  - `exists: true` → `expected present (empty body)`;
  - `equals`/`count` → `body is empty`.
  `b"<html>"` → `body is not JSON`.
- edge JSN-07: validate rejects `count: -1`, `{gte: 3, lte: 1}`, `{}`, `type: "float"`, `keys: ["a", "a"]`, two
  operators, `length: true`.
- edge JSN-08: a run on demo `/messages` with `count` + `type` → pass.

### TestOracle (S7, AC-19..AC-21)
- case ORC-01 (AC-19): accepts `AC-3`, `OR-ART-01`, `A1-B2-C3-4`; rejects `AC-`, `-3`, `ac-1`, `OR--01`, `AC-1-`,
  `AC-x`.
- case ORC-02 (AC-20): exit 4 for each of:
  - a missing file, invalid JSON, `schema: 2`, status `maybe`, id `ac-1`;
  - an absolute path, `../x.json`;
  - a covers id not in the oracle.
  A covered `untestable` id → exit 0 with a warning.
- case ORC-03 (AC-21): validate prints `coverage: 2 of 3 testable ids covered; uncovered: OR-X-3; untestable: 1`; the
  first line stays `OK`.
- case ORC-04 (AC-21): scenarios covering ids via pass, via known-defect only, via a failing scenario and via an
  unselected scenario → `coverage.executed` classes correct (`not_run` for the unselected one), using the final
  attempt; `report.md` has `## Oracle coverage`.
- edge ORC-05: no oracle → no `coverage` key, no section, no validate line.

### TestRedactionPatterns (S8, AC-22)
- case RDP-01: a JWT-shaped value → `[REDACTED:pattern:jwt]`; a captured secret keeps `[REDACTED:capture:x]`.
- case RDP-02: `cap`/`tail` with a pattern match straddling the cut at every offset → never a partial match.
- case RDP-03 (security 1): a 64 KB `eyJ…` input against the lab jwt pattern (`{1,2048}` parts) → linear time
  (< 1 s × `SLOW`), fully redacted.
- case RDP-04 (validate): rejects an invalid regex, `a*`, `a+`, `x{2,}`, `.{0,9000}`, a 201-char regex, a duplicate
  or bad name; accepts a bounded 200-char regex.
- case RDP-05 (security 10): overlapping value and pattern spans → one marker, no residue characters; adjacent
  spans → two markers.
- case RDP-06: the JSON `\/` form of a secret containing `/` is redacted.
- case RDP-07 (perf): 2 000 `add()` calls interleaved with `redact()` stay under a time bound (no full recompile per
  add).
- case RDP-08 (run): every output file is redacted; the step's own `body_contains` sees the raw value (passes).

### TestSensitiveFields (S8, AC-23)
- case TOK-01: an uncaptured `/login` response → `[REDACTED:field:token]`; no raw token anywhere under runs/.
- case TOK-02: `"redact-token-fields": false` → raw token in `http.json`; verdicts identical.
- case TOK-03: keys `access_token`, `Password`, `apiKey`, `api-key`, `refreshTokens` (list), and a nested subtree
  under `credentials` → every string ≥ 8 chars redacted; `token: true`, `password: "short"` and numbers are left
  alone (`MIN_FIELD_LEN`).
- case TOK-04: built-in raw patterns: `Bearer abc.def-123456` in a text/plain body and a truncated `"token":
  "eyJ…` → redacted.
- case TOK-05: response headers `X-Api-Key`, `X-Auth-Token`, `WWW-Authenticate`, `X-Session-Token` → `[MASKED]`.
- edge TOK-06: `test_secret_capture_never_reaches_evidence` still sees `[REDACTED:capture:token]`.

### TestBodyExcerpt (S9, AC-24)
- case EXC-01: a failed `status` on `/bytes?n=2000` → `report.md`: the label line `untrusted response body`, then
  every line indented by 4 spaces, 500 chars + `…[truncated]`; `result.json` step `excerpt` the same.
- case EXC-02: failed `json` → excerpt; a `body_contains`-only failure and a cli failure → none.
- case EXC-03: `body_excerpt(b"\xff\xfe…")` → `[binary N bytes]`; `\x1b[31m` and `\x07` → `\x1b[31m` and `\x07` as
  escaped text; `\n` and `\t` kept.
- case EXC-04 (write-time redaction): a secret captured **after** the failing step's body was observed (a later
  setup/lane step) is still redacted in the excerpt; a secret straddling position 500 leaves no partial.
- case EXC-05: `steps.jsonl` never contains `excerpt_raw`.

### TestRelease110 (S10, AC-25, AC-26)
- case REL-01: `tb.RUNNER_VERSION == "1.1.0"`; `plugin.json` version ≥ 6.11.0.
- case REL-02: `v1rus-testbed run --help` stdout contains each exact phrase: `--retries N`, `"retries": 0..5`,
  `expected-deviation`, `known-defect`, `known_defects`, `unclean-retry`, `"oracle":`, `"redact":`,
  `"redact-token-fields"`, `"engine": "postgres"`, `count`, `keys`, `type`, `length`, `${instance.id}`.
- case REL-03: the 1.0.0 demo templates (`chat`, `chat-never-ready`, `chat-external`, `chat-compose`) validate `OK`
  with no new warning.
- case REL-04: each of `AC-1`..`AC-24` appears in at least one test comment of this file.
- case REL-05: `docs/design/system-testing.md` mentions `expected-deviation`, `known-defect`, `"retries"`,
  `"engine": "postgres"`, `oracle.json`, `"redact"`, `unclean-retry`, and the superuser-function note; its sql
  examples contain no `${instance}` without `.id`; §11 no longer names `oracle.md` as the runner's oracle file.
- case REL-06: `plugins/v1rus-core/README.md` runner entry mentions postgres, known deviations, retries and the RI-12
  visible change.

### Backward compatibility (every step)
The 145 existing tests pass unmodified, except `TestValidate.test_demo_templates_are_valid` gaining `chat-pg` (S5).
Pinned:
- the verdict set and exit codes (`TestVerdicts`);
- the 1.0.0 reset trace (`TestResetRetry`);
- the `[REDACTED:capture:token]` marker;
- the compose command lines (`TestComposeFake`);
- stdlib only and Py 3.9 APIs (`TestCompat*`; `STDLIB` += `sre_parse`).

The RI-12 change is pinned by CLR-06. Runner fixes made in S5/S11/S12 each add a regression test here.

## Fakes / fixtures
- reuse: `tests/testbed_demo/service/chat.py`; demo testbeds `chat`, `chat-external`, `chat-compose`,
  `chat-never-ready`; `DemoProject`, `RunCase`, `ComposeFakeCase`, `run_in_process`, `manifest_of`.
- extend `FAKE_DOCKER`:
  - `DOCKER_FAKE_VOLUMES` (the `config --format json` volumes/tmpfs);
  - `DOCKER_FAKE_FAIL` (a failing subcommand);
  - an `exec` branch: `psql --version` from `DOCKER_FAKE_PSQL_VERSION`; stdin + argv logged; the answer, rc,
    first-N failures and sleep from `DOCKER_FAKE_PSQL_OUT/RC/FAILS/SLEEP`.
- new docker shim (RTD-04): a test-local `docker` script that execs the real docker unless the args contain `compose`
  … `rm`.
- new `tests/testbed_demo/compose/pg.yml`: postgres on tmpfs, trust auth, init SQL read-only, healthcheck, no
  published port, no version pin.
- new `tests/testbed_demo/compose/pg-init/init.sql`: the `notes` table + one row.
- new `tests/testbed_demo/testbeds/chat-pg/testbed.json`:
  - `db`: compose, `reset: none`, postgres `sql`, cli writer, `ready.sql`;
  - `backend`: process `chat.py`, `links: [db]`, `reset: none`, cli seed counter;
  - role `alice`.

## Manual acceptance (evidence committed in this repo with `git add -f`)
- AC-27 (S11): lab branch `spike/runner-1.1`.
  - The 1.0.0 template validates on 1.1.0.
  - `pgq2sql.py --dry-run` reports `unconverted: 0`; `trace.py` checks pass.
  - The clean full run has no `error` and no testbed error.
  - Every verdict difference from `findings/suite-log.md` Run 2 is explained by a listed cause.
  - The suite time is compared with 71 s.
  - Evidence: `.claude/tasks/testbed-runner-fixes/live-acceptance.md` `## AC-27` + `live/clean-1.1-summary.json`.
- AC-28 (S12): `art-lifecycle` and `art-delete-effect` are converted with defects.md-cited deviations and no added
  steps.
  - The clean build gives `pass` with `known_defects`.
  - `run.sh m057 --suite-only`: `art-lifecycle` fails on every attempt (kill).
  - `run.sh m054`: recorded, expected surviving, with a proposed suite change.
  - The clean jar sha256 matches after each replay.
  - Evidence: `## AC-28` + `live/m057-summary.json`, `live/m054-summary.json`.

## Out of scope
- RI-3, RI-5, RI-6 (only the doc mention of `${instance.id}`), RI-7, RI-8, RI-11, RI-17, RI-18.
- GUI surfaces, tester/test-reviewer agents, re-measuring recall, adding steps to frozen lab scenarios, merge to
  main, PR.

<!-- CHECKPOINT: test-plan DONE @ 2026-12-14 (rev 2) -->
<!-- CHECKPOINT: plan DONE @ 2026-12-14 -->
