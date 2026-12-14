# Architecture plan — testbed-runner-fixes

Revision 2 (2026-12-14). Folds in `review-plan-security.md` (10 findings) and `review-plan-redteam.md` (15 gaps),
the updated `requirements.md` (AC-28 on m057, m054 recorded as surviving; `null` bound as text `null`; 1.0.0
verdicts unchanged except the intended RI-12 retry change) and the orchestrator decisions (A-P3 and A-P8 accepted).

## 0. Milestones

One milestone, 12 steps. Ten are code steps of "one coherent piece" size, after splitting the oversized ones. Two
are operational lab steps.

| Milestone | Goal (observable, product keeps working) | ACs | Full-gate check | Depends on |
|---|---|---|---|---|
| **M1 — v1rus-testbed 1.1.0, accepted in the lab** | The runner ships known deviations, clean configurable retries, a PostgreSQL `sql` engine, richer JSON checks, oracle coverage, pattern redaction and body excerpts. The 1.0.0 suite stays green. The lab conduit suite runs on it with `sql` instead of `pgq`, and the converted delete-path scenarios kill m057 (m054 recorded as surviving). | AC-1..AC-28 | `python3 -m unittest tests.test_testbed` **and** `V1RUS_TESTBED_DOCKER_TESTS=1 python3 -m unittest tests.test_testbed.TestPostgresDocker tests.test_testbed.TestRetryDocker tests.test_testbed.TestComposeDocker` **and** `python3 scripts/check-plugins.py --all` **and** `claude plugin validate plugins/v1rus-core --strict` **and** the S12 evidence check | — |

| Step | Title | ACs |
|---|---|---|
| S1 | Deviation: format validation and the surface observe/judge split | AC-5 (AC-1 groundwork) |
| S2 | Deviation: runtime flow, `known-defect` verdict, result/report | AC-1..AC-4, AC-6 |
| S3 | Configurable, clean retry; seed discipline; result shape under N attempts | AC-7..AC-11 |
| S4 | PostgreSQL `sql` engine: guard, binding, driver, ready (fake docker) | AC-12..AC-16 |
| S5 | Real Docker: compose PostgreSQL and clean-retry acceptance tests (runner fixes allowed) | AC-26 docker part: AC-7..AC-10, AC-12..AC-15 |
| S6 | JSON operators, empty body = missing document | AC-17, AC-18 |
| S7 | Oracle file, multi-part `covers`, coverage in validate/result/report | AC-19..AC-21 |
| S8 | Redaction: bounded patterns, sensitive fields, built-in raw patterns, header names | AC-22, AC-23 |
| S9 | Failed-check body excerpt (redacted at write time) | AC-24 |
| S10 | Release 1.1.0: versions, `run --help` epilog, design doc, README, compat sweep | AC-25, AC-26 |
| S11 | Lab: branch `spike/runner-1.1`, `pgq` → `sql`, clean baseline | AC-27 |
| S12 | Lab: delete-path scenarios to `expected-deviation`, replay m057 and m054 | AC-28 |

## 1. Summary & assumptions

`plugins/v1rus-core/scripts/v1rus-testbed` (stdlib Python 3.9, 6167 lines, `RUNNER_VERSION` 1.0.0) gets the
spike fixes (RI-1, RI-2, RI-4, RI-9, RI-10, RI-12..RI-16) as 1.1.0. All new keys are optional and `SCHEMA` stays 1.
1.0.0 templates validate unchanged.

**Visible changes for 1.0.0 templates.** These go in the release notes (README entry and design §10):
1. **RI-12 (intended, changes verdicts only here):** a failed scenario on a component with explicit `reset: none`
   now retries on a **wiped** component, or is **not retried** (`retry: "skipped"`, `unclean-retry: …`) when that
   component cannot be wiped. A 1.0.0 "fail → pass on dirty state" flaky pass can therefore become `fail`. No other
   verdict changes.
2. Seeds no longer re-run after a restart without a wipe (RI-13 defect fix). Verdicts change only where 1.0.0 errored
   on a repeated seed.
3. Evidence redacts sensitive JSON fields, `Bearer …` tokens and `"token": "…"` text by default (opt out:
   `"redact-token-fields": false`). A failing wipe is now a testbed `error` (1.0.0 ignored it).

**No stack profile was available** (python, a stdlib CLI inside a plugin marketplace). Vocabulary, test layout and
conventions come from `CLAUDE.md`, `docs/CONVENTIONS.md` and the runner itself: validation
(`TemplateValidator`, `StepChecker`), runtime (`Testbed`, `Source`, `ScenarioRun`, `Runner`), surfaces (`Surface`
subclasses), outputs (`Evidence`, `Redactor`, `render_report`), CLI (`build_parser`, `cmd_*`).

**Line references are hints at `8ef5d75` and will drift.** Every step locates code by symbol (`grep -n "def
<name>\|class <name>"`) before editing. The symbols are named in every work item.

Planner assumptions (the requirements' ASSUMPTION/DECISION lines are settled):
- **A-P1** `expected-deviation` on `http`, `cli` and `sql` steps only. It is judged on the **same observation** as
  the oracle (never re-requested). A sql deviation with its own `query` runs that read-only query once; `exec` is
  never repeated.
- **A-P2** `wait` + deviation: the oracle polls to its timeout, then the deviation is judged once on the final
  observation.
- **A-P3 (accepted)** on a `known-defect` step the 5xx invariant does not apply, and log-invariant hits stay suspects.
- **A-P4** the AC-4 "later step uses an unset variable" case cannot be reached end to end (fail-stop). It is
  guarded in `ScenarioRun` (`uncaptured` → `fail` with a named message) and unit-tested.
- **A-P5** only an **explicit** `"reset": "none"` counts for wipe/unclean-retry. An `external` component without
  `reset` behaves as in 1.0.0. "base" in AC-8 = a source the runner cannot drive (`UnsupportedSource`).
- **A-P6** wipeable compose service, from `docker compose config --format json`: every `volumes` entry is an
  anonymous `volume` (no `source`), a `tmpfs`, or a `bind` with `read_only: true`; a `tmpfs:` key is fine. Anything
  else, or an unexpected shape, or a failed `config` → not wipeable (fail safe). Cached per `Testbed`.
- **A-P7** in one `reset()`, a component seeds iff it, or one of its transitive `links`, was wiped in that reset.
- **A-P8 (accepted)** postgres rejections, psql `ERROR`s, a stopped service, a timeout and the row cap are `error`.
- **A-P9 (DECISION)** list params bind `p1..pN`; object keys bind by name (`^[a-z_][a-z0-9_]*$`). `null` binds as
  the **text `null`** (as 1.0.0 `pgq`). bool → `true`/`false`, numbers → text, object/list → JSON text. NUL and lone
  surrogates are rejected.
- **A-P10** SQL text guard = the lexer in §5 (always on, in validate **and** inside `pg_query`). Server-side:
  extended protocol (`\bind … \g`) when the container psql is ≥ 16, `default_transaction_read_only`,
  `BEGIN READ ONLY … ROLLBACK` and a subquery wrap. **Read-only mode does not neutralise superuser functions**
  (`COPY … TO PROGRAM`, `pg_read_file`, `lo_export`, `dblink`). Templates are trusted code; the docs say so.
- **A-P11 (versions)** each commit that touches `plugins/` raises `v1rus-core` **patch by one from HEAD's
  version**, as the pre-commit hook demands. S10 sets **6.11.0** and `RUNNER_VERSION = "1.1.0"`. Any runner fix
  after S10 (S11/S12) raises 6.11.x by one. Steps that touch only `tests/`, `docs/` or the task folder do not bump.
- **A-P12** lab replays use the lab tooling unchanged (`mutants/run.sh <id> --suite-only`, template default
  retries = 1), with `MUT_TIMEOUT=3600`, a new freeze file and `MUTANTS_RESULTS=mutants/results-runner-1.1`.
- **A-P13 (DECISION)** no step is added to any frozen scenario. m054 is replayed and recorded as surviving (no
  frozen scenario deletes a favorited article); the evidence proposes the suite change (report recommendation 5).
- **A-P14** converted lab scenarios **keep** the `defect-known` tag. `trace.py companions` requires originals to be
  tagged, and `measure.py` keeps its rules. AC-28 reads the converted scenarios' verdicts directly.
- **A-P15** runner fixes found by real-Docker or lab steps (S5, S11, S12) are allowed in those steps. Each gets a
  regression test in `tests/test_testbed.py` and a version bump per A-P11.

## 2. Existing code audit (reuse vs. new)

- reuse `StepResult` (~3551): extend with `obs`, `mismatch`, `defect`, `excerpt_kinds`, `excerpt_raw`.
- reuse `http_expect`/`http_capture` (~3775/3815), `sql_expect`/`sql_cell` (~4461/4482): become `judge`/`take_captures`.
- refactor `HttpSurface.execute`, `CliSurface.execute`, `SqlSurface.execute`: observe vs judge+capture.
- reuse `VERDICT_ORDER`, `scenario_verdict`, `combine_retry`, `run_exit` (~5296–5332): `combine_retry` wraps the new
  `combine_attempts` (existing tests call it).
- reuse `Runner.run_scenarios` (~5398), `Runner.mark_flaky`, `Runner.reset`; replace the single retry by a loop.
- reuse `Testbed.reset_plan`/`reset`/`start_component(seed=…)` (~3275–3351).
- reuse `ProcessSource.wipe`, `ComposeSource.wipe`, `ComposeSource.check_published` (shares a cached `config`).
- reuse `compose_argv`/`compose_run`; new sibling `compose_exec` (stdin input, output cap).
- reuse `ready_check` kind `sql`; `Testbed.sql_path` gains `sql_spec`.
- reuse `Redactor` (~346): patterns and span union inside the same pass; `mask_headers` gets name patterns.
- reuse `Evidence`, `render_report`, `Runner.result`, `Runner.write_outputs`.
- reuse `TemplateValidator.run`, `StepChecker._surface`, `StepChecker.scenario`, `TEMPLATE_KEYS`,
  `ENVELOPE_KEYS`, `COVERS_RX`, `build_parser`.
- tests reuse: `DemoProject`, `RunCase`, `ComposeFakeCase` + `FAKE_DOCKER`, `TestComposeDocker`,
  `TestCompatMore`, `run_in_process`, `manifest_of`; demo service `chat.py` (`/health`, `/login`, `/users`,
  `/messages`, `/boom`, `/bytes`, `/echo-secret`).
- new fixtures (S5): `tests/testbed_demo/compose/pg.yml`, `tests/testbed_demo/compose/pg-init/init.sql`,
  `tests/testbed_demo/testbeds/chat-pg/testbed.json`.
- lab reuse: `mutants/run.sh` (`--suite-only`, `MUT_NOPATCH`, `MUTANTS_RESULTS`, `FREEZE_FILE`, `MUT_TIMEOUT`;
  writes `jar_sha256` into the result meta; does **not** rebuild the clean jar afterwards), `tools/trace.py`
  (`freeze-hash`, `effects` treats only surface `pg` as a DB check, `companions`, `verdicts`),
  `.claude/tasks/testbed-agent-spike/env.sh` (`TESTBED` = this repo's runner, `conduit_build`). The lab
  postgres image is `postgres:18-alpine` (psql 18).

## 3. Template and scenario format (validation layer)

- `TEMPLATE_KEYS` += `retries` (int 0..5, not bool), `oracle`, `redact`, `redact-token-fields` (bool, default true).
- `oracle` (S7): a relative file name, no placeholders, resolving inside the template folder. JSON
  `{"schema": 1, "items": {id: {"status": "testable"|"untestable", "note": str}}}`; ids match `COVERS_RX`; unknown
  keys rejected. Stored as `tpl.oracle`.
- `redact` (S8): list of `{"name": KEY_RX, "regex": str, "notes"?}`. Rejects: not a list, a duplicate name, an
  invalid regex, a regex longer than 200 characters, a regex whose width (`getwidth()` from
  `re._parser`/`sre_parse`) has min < 1 or max > `PATTERN_WINDOW` (8192). The width rule rejects unbounded
  `+`/`*`/`{n,}` and replaces the empty-match check.
- `sql` surface (S4): `engine` (`sqlite` default | `postgres`), `service`, `database`, `user`. For postgres:
  - `service` must match `^[A-Za-z0-9][A-Za-z0-9_.-]*$` and be one of the component's compose `services`;
  - `database`/`user` must match `^[A-Za-z_][A-Za-z0-9_$]*$`;
  - no placeholders; `path` is forbidden; the source must be `compose`.
  For SQLite, `path` stays required, as in 1.0.0.
- `ready.sql`: accepted with a sql surface of either engine. For postgres, the ready SQL passes the lexer guard.
- `ENVELOPE_KEYS` += `expected-deviation`; `StepChecker.deviation()` (S1) checks it. Rejected: in seeds (component
  and role), on a surface type other than http/cli/sql, without the step's own `expect`, without `defect`
  (non-empty, `ID_RX`), and with unknown keys (`defect`, `expect`, `notes` allowed). Its `expect` goes through the
  surface's new `check_expect`.
- Each surface's `check_step` moves its `expect` part into `check_expect(exp, file, path, chk, ctx, st)` and
  reuses it for the deviation. `SqlSurface.raw_text_fields` += `expected-deviation`.
- Postgres step checks (`SqlSurface.check_engine_step`, S4): `exec` rejected; the lexer guard on every query
  (oracle and deviation); object param names per A-P9; every `:'name'` must name a bound param.
- `expect.json` (S6): operators `equals|contains|exists|count|keys|type|length`, exactly one per entry;
  - `count`/`length`: int ≥ 0 or `{gte, lte}` (at least one bound, ints ≥ 0, gte ≤ lte);
  - `keys`: list of unique strings;
  - `type`: one of `string number integer boolean null object array`.
- `COVERS_RX` → `^[A-Z][A-Z0-9]*(-[A-Z0-9]+)*-\d+$` (S7). With an oracle: unknown covers id = error; a covered
  `untestable` id = warning.

## 4. Runtime model (verdicts, retry, reset, seeds)

- Step verdicts add `known-defect`. The step order is `fail > error > unverified > known-defect > pass`.
  `scenario_verdict` maps `known-defect` → `pass`, so scenario verdicts, counts and exit codes keep their 1.0.0
  sets.
- Deviation flow in `ScenarioRun.k_surface` (S2):
  1. The oracle `execute` ends in `fail` with `res.mismatch` and the step has a deviation →
     `surface.deviation(st, res, dev_expect, scope)`.
  2. The deviation matches → `known-defect`, reason `known defect <id>: <oracle problems>`, captures taken from
     the deviation observation. A missing capture → `fail`: `capture <var> unavailable after known deviation <id>:
     …`.
  3. No match → `fail`, reason `<oracle problems>` + newline + `deviation <id>: <deviation problems>`.
  4. The oracle passes on a deviation step → `pass`, record `deviation_gone: <id>`, reason `deviation no longer
     observed (<id>)`.
  `mismatch` is true only when expectations ran and failed. A timeout, a connection error, a capture failure on an
  oracle pass or the 5xx invariant never trigger the deviation.
- `ScenarioRun.step` applies captures for `pass` and `known-defect`. `apply_log_hits` leaves `known-defect` alone.
  `ScenarioRun.uncaptured` is the A-P4 guard.
- **Retry loop (S3).** `Runner.retries` = `--retries` if given, else template `retries`, else 1.
  1. Run attempt 1.
  2. While the last verdict is `fail`, attempts ≤ retries and there is no cancel: compute (once per scenario)
     `unclean = tb.unclean_components()`. Non-empty → stop with entry `retry: "skipped"`,
     `reason: "unclean-retry: <c> cannot be wiped (<why>)"`. Empty → `Runner.reset(retry=True)`, then the next
     attempt.
  3. Combine with `combine_attempts(verdicts)`:
     - the last verdict is `pass`/`unverified` after ≥ 2 attempts → that verdict, `flaky`;
     - the last is `error` after ≥ 2 → `fail`, `retry errored`, or `retry interrupted` when cancelled (kept from
       1.0.0);
     - otherwise `fail`.
- **Result shape under N attempts (S3, red-team gap 14):**
  - `attempts[]` holds every attempt in order;
  - the **final attempt** feeds `known_defects`, `deviations_gone` and executed coverage (S7);
  - `mark_flaky` runs for any flaky verdict, whatever the attempt count; the ledger reason comes from attempt 1;
  - `result.json` gains top-level `retries` (the effective value) and per scenario `retry` (`"skipped"` only).
- **Clean reset (S3).**
  - `Testbed.reset(trace, retry=False)` → `reset_plan(retry)`: with `retry=True`, every lifecycle component with
    explicit `reset: none` joins `wipe` and `restart`.
  - `seed_set` = wipe ∪ transitive dependents (A-P7); `start_component(c, fresh=False, seed=c in seed_set)`.
  - Between scenarios (`retry=False`) the behaviour is 1.0.0.
  - `Source.wipeable()`: Process → true; Compose → A-P6; External/Unsupported → false.
  - `Testbed.unclean_components()` lists the explicit `reset: none` components that are not wipeable.
  - `ProcessSource.wipe` and `ComposeSource.wipe` raise `TestbedError(c, "wipe", …)` on failure. `Runner.reset`
    turns that into `testbed_error {during: reset, stage: wipe}` and ends the run (AC-9).

## 5. Surfaces and outputs

- **Surface split (S1).**
  - `Surface.judge(step, obs, expect, scope)` → problems.
  - `Surface.take_captures(step, obs)` → `(captures, problem)`.
  - `Surface.deviation(step, res, dev_expect, scope)`: by default substitutes the block, then judges and captures
    on `res.obs`.
  - Observations: http `(status, headers, data)`, cli `(code, stdout, stderr)` (the shell 126/127 rule stays first;
    a timeout has no `obs`), sql `(cols, rows)`. A sql `deviation` with its own query re-runs that query read-only.
- **PostgreSQL engine (S4).** Module-level, next to `SqlSurface`:
  - `pg_lex(sql)` → tokens, or raises `PgError`. States: normal; `'…'` with `''` escape (also after an `E`, `U&`
    or `N` prefix); `"…"` with `""`; dollar quotes `$tag$…$tag$` (tag `[A-Za-z_][A-Za-z0-9_]*` or empty); `--` to
    end of line; nested `/* … */`. Rejected:
    - any unterminated construct;
    - a backslash anywhere (psql meta-commands such as `\!` would run a shell inside the container);
    - in the normal state, a `;` other than **one trailing `;`**, which is stripped before wrapping (trailing
      whitespace and comments may follow it);
    - in the normal state, any `:` other than `::` and `:'name'`, where `name` is a bound param (`:name`,
      `:"name"`, `:{?name}` are rejected).
  - `pg_bind(params)` → `[(name, text)]` (A-P9).
  - `psql_quote(text)`: `'` + escape `\`→`\\`, `'`→`\'`, LF→`\n`, CR→`\r`, TAB→`\t`, any other C0 or DEL→`\xHH`
    + `'`; NUL and lone surrogates rejected.
  - `pg_script(lexed, binds, cap, bind_mode)`:
    - always `\set ON_ERROR_STOP on`, `BEGIN READ ONLY;`, …, `ROLLBACK;`;
    - query = `SELECT coalesce(json_agg(row_to_json(t)), '[]'::json) FROM (SELECT * FROM (<sql>) q LIMIT
      <cap+1>) t`;
    - `bind_mode` (psql ≥ 16): each `:'name'` is rewritten to `$k` by the lexer, and the statement ends
      `\bind <psql_quote(v1)> … \g` (extended protocol: one statement only, parameters typed by the server);
    - otherwise: one `\set name <psql_quote(v)>` per bind, and the statement ends with `;` (the `:'name'`
      interpolation of psql).
    - The script is never written to evidence.
  - `pg_parse(stdout)` → `(cols, rows)`:
    - stdout must be exactly one JSON array (else `PgError("unexpected psql output")`, never zero rows);
    - an `object_pairs_hook` keeps duplicate column names and their order;
    - nested values become dicts;
    - `RecursionError`/`ValueError` become `PgError`;
    - zero rows → `cols = []` (documented: `empty`/`count` work, capture fails).
  - `compose_exec(inst, args, input_text, timeout, cap)`: the `compose_run` env/cwd/session, stdin = PIPE, stdout
    capped at `CAPTURE_LIMIT` (over the cap → `PgError`).
  - `SqlSurface.psql_version()`: `exec -T <service> psql --version`, cached per surface; it sets `bind_mode` for
    psql ≥ 16.
  - `SqlSurface.pg_query(sql, params, timeout)`: lex + bind + script **inside** (covers oracle, deviation, `wait`
    and `ready`). Then argv `exec -T -e PGAPPNAME=v1rus-tb-<nonce> -e PGOPTIONS=<-c
    default_transaction_read_only=on -c statement_timeout=<ms> -c lock_timeout=<ms> -c
    idle_in_transaction_session_timeout=<ms>> <service> psql -X -q -A -t -w -v ON_ERROR_STOP=1 -U <user> -d
    <database> -f -`. No value is in argv.
    - Exit ≠ 0 → `PgError` with the **first `ERROR:` line** only, or `postgres service <s> is not running`.
    - A server statement-timeout error → `PgError("query timed out after …")`.
    - The subprocess timeout is `timeout + DEFAULTS["pg_grace"]` (30 s). On expiry, best effort: a second
      `compose_exec` running `select pg_terminate_backend(pid) from pg_stat_activity where application_name =
      '<runner-generated name>'`, then `PgError("query timed out …")`.
    - More than `PG_ROW_CAP` (1000) rows → `PgError`.
    - `exec` reaching runtime on postgres → `error` (defence in depth).
  - `SqlSurface.execute`: engine branch; `PgError` → `StepResult("error", "postgres: …")`. Evidence `sql.json`:
    engine, service, query and params (redacted).
  - `ready_check` `sql`: postgres → `pg_query(val, None, min(remaining, 2 s))`; `PgError` → `(False, msg)` until the
    ready timeout.
- **JSON operators (S6).** `http_expect`: empty body (`data.strip() == b""`) is a missing document — `exists:
  false` passes, `exists: true` → `json <p>: expected present (empty body)`, any other operator → `json <p>: body is
  empty`. A non-empty non-JSON body → `body is not JSON` (1.0.0 text). New `json_operator(op, want, got)`. A missing
  path with the new operators → `path missing`; `equals`/`contains` keep `not found`.
- **Oracle coverage (S7).** `oracle_coverage(tpl, all_scenarios)` → static `{testable, covered, uncovered,
  untestable}`. `executed_coverage(static, results)` per id: passed > known_defect > failed_or_not_reached >
  not_run, from each scenario's **final** verdict and **final-attempt** `known_defects`. `cmd_validate` prints
  `coverage: …` after OK/errors/warnings. `result.json` `coverage` and the report's `## Oracle coverage` appear only
  with an oracle.
- **Redaction (S8).**
  - `Redactor` keeps value forms and patterns. `redact`/`_pieces` compute value spans and pattern spans on the
    **raw** text, merge them as a **union** (overlaps become one marker; a value marker wins the name), then emit
    markers (`[REDACTED:pattern:<name>]` for patterns).
  - `cap`/`tail` widen the scan window by `max(max_len, PATTERN_WINDOW)` when patterns exist. Bounded width makes
    the straddle guarantee exact.
  - `encodings` += the JSON `\/` form.
  - Compile cost: a base alternation plus a pending list (≤ 64 forms) compiled separately and merged when full. No
    full recompile per `add`, so a long suite is no longer quadratic.
  - Built-in raw patterns, on with `redact-token-fields`:
    - `bearer` `Bearer\s+[A-Za-z0-9._~+/=-]{8,512}`;
    - `kv-token` `"(?i:[A-Za-z_-]{0,32}(?:token|secret|password|passwd|api[_-]?key|authorization|jwt|credential)s?)"\s{0,8}:\s{0,8}"[^"\\]{1,4096}"`.
    Both have bounded width. They cover non-JSON and truncated bodies.
  - `register_sensitive_fields(redactor, obj)`: walks JSON (depth ≤ 32). For a key matching
    `(?i)(token|secret|password|passwd|api[_-]?key|authorization|jwt|credential)s?$`, every string in its
    **subtree** of length ≥ `MIN_FIELD_LEN` (8) is added as `field:<key>`. It runs at the end of
    `HttpSurface.execute` (request JSON, response body) and on cli stdout that parses as JSON, **after** the
    step's own captures, so `capture:<var>` markers are kept.
  - `mask_headers`: a name set (`authorization`, `proxy-authorization`, `cookie`, `set-cookie`,
    `www-authenticate`, `x-api-key`, `x-auth-token`, `x-csrf-token`) plus the suffix pattern
    `(?i)(token|secret|api[-_]?key)$`.
  - Checks and captures always see raw values.
- **Body excerpt (S9).**
  - `ScenarioRun.k_surface` keeps the raw response body as `excerpt_raw` (first 500 + `PATTERN_WINDOW` +
    `max_len` bytes, not serialised to `steps.jsonl`) for a final `fail` of an http step whose problems include
    `status` or `json`.
  - At `Runner.result()`/`write_outputs` time, `body_excerpt(raw, redactor)` runs:
    - non-UTF-8 → `[binary N bytes]`;
    - otherwise redact, then cut to 500 with `…[truncated]`;
    - C0/C1 control characters except `\n`/`\t` become `\xNN`.
    The result goes to the step's `excerpt`.
  - `render_report` writes a line `untrusted response body (redacted, ≤ 500 chars):`, then every excerpt line
    indented by 4 spaces.
- **Outputs.**
  - Entry fields: `known_defects`, `deviations_gone`, `retry`.
  - `result.json`: `retries`, `coverage`.
  - Report sections: `## Known defects`; unclean reason under Failures; `## Oracle coverage`; the Scenarios suffix
    `(known defects: …)`.
  - A two-line deviation reason renders as two bullet lines.

## 6. CLI wiring and docs

- The `run` subparser gets `--retries N`, range-checked in `run_selected` → `Usage` (exit 4).
- `Ctx.token_fields`. `cmd_run`/`cmd_up` call `ctx.redactor.set_patterns(...)` after validation.
- **`--help` (S10):** the epilog goes on the **`run` subparser** (`RawDescriptionHelpFormatter`), because
  `v1rus-testbed run --help` is what users read. The module docstring mirrors it.
  - Exact phrases checked by REL-02: `--retries N`, `"retries": 0..5`, `expected-deviation`, `known-defect`,
    `known_defects`, `unclean-retry`, `"oracle":`, `"redact":`, `"redact-token-fields"`, `"engine": "postgres"`,
    `count`, `keys`, `type`, `length`, `${instance.id}`.
- `RUNNER_VERSION` → `1.1.0`; `plugin.json` per A-P11; `plugins/v1rus-core/README.md` runner entry (visible changes
  §1).
- `docs/design/system-testing.md`:
  - §8: sql engine keys, `retries`, `oracle`, `redact`, `${instance.id}`;
  - §9: `expected-deviation`, JSON operators, covers id form;
  - §10: `known-defect`, pass with `known_defects`, retries/clean retry/`unclean-retry` and the RI-12 visible
    change, coverage, redaction defaults, body excerpt;
  - §11: the oracle file is `oracle.json` (not `oracle.md`);
  - the security note (A-P10).
- Self-questions:
  - validation stays static (no Docker in `validate`); wipeability and the psql version are runtime facts;
  - no new global state (per `Ctx`/`Runner`/`Testbed`);
  - Py 3.9 and stdlib only: `re._parser` with a fallback to `sre_parse` (add `sre_parse` to
    `TestCompatMore.STDLIB`).
- Convention skills: `v1rus-core:v1rus-code-policies`, `v1rus-core:v1rus-workflow`, `v1rus-core:v1rus-sources`
  (psql meta-command quoting, `\bind`, `docker compose config` JSON: official docs only).

## 7. File-by-file work list

`R` = `/home/yegor/develop/v1rus-claude-plugins/plugins/v1rus-core/scripts/v1rus-testbed`,
`T` = `/home/yegor/develop/v1rus-claude-plugins/tests/test_testbed.py`,
`PJ` = `/home/yegor/develop/v1rus-claude-plugins/plugins/v1rus-core/.claude-plugin/plugin.json`,
`LAB` = `/home/yegor/projects/testbed-lab`, `TASK` = `/home/yegor/develop/v1rus-claude-plugins/.claude/tasks/testbed-runner-fixes`.

Rules for every step:
- Run from the repo root.
- Locate code by symbol; line numbers are hints.
- Bump `PJ` per A-P11 when `plugins/` changes.
- `python3 -m unittest tests.test_testbed` must stay green; the existing 145 tests are unmodified unless a step says
  otherwise.
- Write the step's tests (ids in `test-plan.md`) in the same step.
- Run `python3 scripts/check-plugins.py --all`.

### S1 — Deviation: validation and observe/judge split (AC-5)
- `R`:
  - `ENVELOPE_KEYS`;
  - new `StepChecker.deviation`, called from `StepChecker._surface`;
  - `check_expect` extracted from `HttpSurface.check_step`, `CliSurface.check_step`, `SqlSurface.check_step`;
  - `SqlSurface.raw_text_fields`; `StepResult` fields;
  - `Surface.judge`/`take_captures`/`deviation`;
  - the three `execute` methods set `obs` and `mismatch`, behaviour otherwise unchanged.
- `T`: `TestDeviationValidate` (DEV-V*), `TestDeviationUnits` DEV-U4.
- Check: `python3 -m unittest tests.test_testbed.TestDeviationValidate tests.test_testbed.TestDeviationUnits && python3 -m unittest tests.test_testbed && python3 scripts/check-plugins.py --all`

### S2 — Deviation: runtime, verdict, outputs (AC-1..AC-4, AC-6)
- `R`:
  - `ScenarioRun.k_surface` (deviation flow, `uncaptured`), `ScenarioRun.step` (captures for `known-defect`),
    `apply_log_hits`, `ScenarioRun.execute` (`known_defects`, `deviations_gone`), `ScenarioRun.summary`;
  - `VERDICT_ORDER`, `scenario_verdict`;
  - `Runner.run_scenarios` entry fields;
  - `render_report` (`## Known defects`, two-line reasons, Scenarios suffix).
- `T`: `TestDeviationRun` (DEV-R*), `TestDeviationUnits` DEV-U1..U3.
- Check: `python3 -m unittest tests.test_testbed.TestDeviationRun tests.test_testbed.TestDeviationUnits tests.test_testbed.TestVerdicts && python3 -m unittest tests.test_testbed && python3 scripts/check-plugins.py --all`

### S3 — Retry, clean reset, seeds, N-attempt result shape (AC-7..AC-11)
- `R`:
  - `TEMPLATE_KEYS` + `TemplateValidator.run` (retries);
  - `Source.wipeable` and the overrides; `ComposeSource.config_json` (cache shared with `check_published`);
  - wipe error handling in both wipes;
  - `Testbed.reset_plan`/`reset`/`unclean_components`;
  - `combine_attempts` + `combine_retry`;
  - `Runner.__init__`/`run_scenarios`/`reset`/`mark_flaky`/`result`;
  - `build_parser` (`--retries` on `run`), `run_selected`.
- `T`: `TestRetryCount`, `TestCleanRetry`, `TestSeedDiscipline`, `TestWipeableFake` (`FAKE_DOCKER`:
  `DOCKER_FAKE_VOLUMES`, `DOCKER_FAKE_FAIL`), `TestVerdicts` VER-02, `TestAttemptShape`.
- Check: `python3 -m unittest tests.test_testbed.TestRetryCount tests.test_testbed.TestCleanRetry tests.test_testbed.TestSeedDiscipline tests.test_testbed.TestWipeableFake tests.test_testbed.TestAttemptShape tests.test_testbed.TestResetRetry tests.test_testbed.TestComposeFake && python3 -m unittest tests.test_testbed && python3 scripts/check-plugins.py --all`

### S4 — PostgreSQL engine (AC-12..AC-16, fake Docker)
- `R`:
  - `DEFAULTS` (`pg`, `pg_grace`), `PG_ROW_CAP`, `PATTERN_WINDOW` (defined here for reuse);
  - `SqlSurface.config_keys`/`check_config`, new `SqlSurface.check_engine_step` (called from
    `StepChecker._surface`), `TemplateValidator.ready`;
  - new `compose_exec`;
  - new `PgError`, `pg_lex`, `pg_bind`, `psql_quote`, `pg_script`, `pg_parse`;
  - `SqlSurface.psql_version`/`pg_query`/`execute`; `ready_check` (sql); `Testbed.sql_spec`.
- `T`: `TestPgUnits`, `TestPgValidate`, `TestPgFake` (`FAKE_DOCKER` `exec` branch: `psql --version` answer from
  `DOCKER_FAKE_PSQL_VERSION`; logs argv + stdin; answer/rc/first-N-fail from `DOCKER_FAKE_PSQL_*`).
- Check: `python3 -m unittest tests.test_testbed.TestPgUnits tests.test_testbed.TestPgValidate tests.test_testbed.TestPgFake tests.test_testbed.TestCompatMore && python3 -m unittest tests.test_testbed && python3 scripts/check-plugins.py --all`

### S5 — Real Docker acceptance (AC-26 docker: AC-7..AC-10, AC-12..AC-15)
- Create `tests/testbed_demo/compose/pg.yml` (official postgres alpine image, no version pin, `POSTGRES_HOST_AUTH_METHOD:
  trust`, throwaway db/user literals, `tmpfs: [/var/lib/postgresql]`, `./pg-init:/docker-entrypoint-initdb.d:ro`,
  `pg_isready` healthcheck, no published port).
- Create `tests/testbed_demo/compose/pg-init/init.sql` (`notes(id serial, body text, flag boolean, maybe text)` + one
  row).
- Create `tests/testbed_demo/testbeds/chat-pg/testbed.json`: `db` (compose, `reset: none`, postgres `sql`, cli
  writer `sh`, `ready.sql`); `backend` (process `chat.py`, `links: [db]`, `reset: none`, cli seed counter); role
  `alice`.
- `T`:
  - `TestPostgresDocker` (PGD-01..06, including the adversarial parity table against real psql in both bind
    modes);
  - `TestRetryDocker` (RTD-01..04; RTD-04 uses a `docker` PATH shim delegating to the real docker except `compose
    … rm`);
  - `TestComposeDocker` += RTD-05;
  - `TestValidate.test_demo_templates_are_valid` += `chat-pg`.
- Runner fixes found here are allowed per A-P15 (bump + regression test).
- Check: `python3 -m unittest tests.test_testbed && V1RUS_TESTBED_DOCKER_TESTS=1 python3 -m unittest tests.test_testbed.TestPostgresDocker tests.test_testbed.TestRetryDocker tests.test_testbed.TestComposeDocker && python3 scripts/check-plugins.py --all`

### S6 — JSON operators (AC-17, AC-18)
- `R`: `HttpSurface.check_expect` (json rules), `http_expect`, new `json_operator`, `JSON_TYPES`.
- `T`: `TestJsonOperators`.
- Check: `python3 -m unittest tests.test_testbed.TestJsonOperators && python3 -m unittest tests.test_testbed && python3 scripts/check-plugins.py --all`

### S7 — Oracle (AC-19..AC-21)
- `R`:
  - `COVERS_RX`, `TEMPLATE_KEYS`, `TemplateValidator.oracle`, `Template.oracle`;
  - `StepChecker.scenario` (covers);
  - new `oracle_coverage`/`executed_coverage`;
  - `cmd_validate`, `cmd_run`/`run_selected` (all scenarios to `Runner`), `Runner.result`, `render_report`.
- `T`: `TestOracle`.
- Check: `python3 -m unittest tests.test_testbed.TestOracle tests.test_testbed.TestValidate && python3 -m unittest tests.test_testbed && python3 scripts/check-plugins.py --all`

### S8 — Redaction (AC-22, AC-23)
- `R`:
  - `Redactor` (`set_patterns`, span union, windows, `\/` form, two-tier compile, built-in patterns);
  - `mask_headers`; `TEMPLATE_KEYS`; `TemplateValidator.redaction` (width rule);
  - `Ctx.token_fields`; `cmd_run`/`cmd_up`;
  - new `register_sensitive_fields`, called in `HttpSurface.execute`/`CliSurface.execute`.
- `T`: `TestRedactionPatterns`, `TestSensitiveFields`, `TestCompatMore.STDLIB` += `sre_parse`.
- Check: `python3 -m unittest tests.test_testbed.TestRedactionPatterns tests.test_testbed.TestSensitiveFields tests.test_testbed.TestRedaction tests.test_testbed.TestRedactionEndToEnd tests.test_testbed.TestRunCli tests.test_testbed.TestCompatMore && python3 -m unittest tests.test_testbed && python3 scripts/check-plugins.py --all`

### S9 — Body excerpt (AC-24)
- `R`: `StepResult.excerpt_raw`; `ScenarioRun.k_surface`/`summary` (raw kept, not serialised); new
  `body_excerpt`; `Runner.result`/`write_outputs` (excerpt built at write time); `render_report`.
- `T`: `TestBodyExcerpt`.
- Check: `python3 -m unittest tests.test_testbed.TestBodyExcerpt tests.test_testbed.TestRunCli && python3 -m unittest tests.test_testbed && python3 scripts/check-plugins.py --all`

### S10 — Release 1.1.0 (AC-25, AC-26)
- `R`: `RUNNER_VERSION = "1.1.0"`; module docstring; `run` subparser epilog. `PJ` → `6.11.0`.
- Update `plugins/v1rus-core/README.md` (runner entry + visible changes) and `docs/design/system-testing.md`
  (§8–§11 + security note, per §6).
- `T`: `TestRelease110` (REL-01..06).
- Check: `python3 -m unittest tests.test_testbed && V1RUS_TESTBED_DOCKER_TESTS=1 python3 -m unittest tests.test_testbed.TestPostgresDocker tests.test_testbed.TestRetryDocker tests.test_testbed.TestComposeDocker && python3 scripts/check-plugins.py --all && claude plugin validate plugins/v1rus-core --strict && python3 plugins/v1rus-core/scripts/v1rus-testbed run --help | grep -q 'expected-deviation'`

### Shared rules for S11 and S12 (lab, a separate repo: one-way doors)
- **Allowed in LAB:** only the local branch `spike/runner-1.1`.
  - Never commit to, reset, rebase or push `spike/testbed-agent`. No `git push`, no `git remote add`.
  - `tools/pgq` stays byte-identical (`run.sh` refuses otherwise).
  - M4 results under `mutants/results/` stay untouched; this work writes `mutants/results-runner-1.1/`.
- **Resume:** if `spike/runner-1.1` exists, `git -C LAB switch spike/runner-1.1` (never recreate it). Read `git -C
  LAB status --porcelain`, `git log spike/testbed-agent..spike/runner-1.1` and the existing results/evidence, and
  continue from the first unfinished sub-step. A dirty tree from an interrupted step: finish or revert only files
  this plan names. The SUT tree must be clean (`run.sh` refuses otherwise).
- **Long runs:**
  - never a foreground Bash call over ~10 minutes. Start each `run.sh`/`run` detached: `setsid nohup bash -c
    '<cmd>; echo $? > <dir>/exit' > <dir>/out.log 2>&1 &` and record the pid;
  - poll in loops of ≤ 9 minutes (`until [ -s <dir>/exit ] || (( SECONDS > 540 )); do sleep 15; done`), repeated;
  - on `MUT_TIMEOUT` (run.sh exit 124) or no exit file after 75 min: `$TESTBED down --label m-<id>` (plus
    `--orphans`), re-run once; a second timeout is recorded in the evidence as `timeout` and the step continues;
  - record each suite's wall time against the 71 s 1.0.0 suite timing as a **cost finding** (clean retry resets
    included).
- **Clean jar:** `run.sh` leaves the mutant jar in `target/`.
  - Before recording any deviation and at the end of each lab step, rebuild the clean jar (`conduit_build` from
    `env.sh`).
  - Check `sha256sum target/*.jar` (excluding `*.original`) equals `jar_sha256` of the clean result
    (`mutants/results-runner-1.1/clean-1.1.json`, written by S11).
  - A mismatch stops the step with a blocker.
- **Commits:** lab results, freeze files and scenario/tool changes are committed on `spike/runner-1.1`; at the end
  `git -C LAB status --porcelain` is empty. Evidence in **this** repo lives in `TASK/live-acceptance.md` and
  `TASK/live/*.json` and is committed here with `git add -f` (`.claude/tasks/` is git-excluded). No `plugins/`
  change → no bump, so the mission sees a new commit. Evidence holds redacted verdict summaries only (no bodies, no
  tokens).
- **Runner fixes** found here: allowed per A-P15.

### S11 — Lab: `pgq` → `sql`, clean baseline (AC-27)
1. Preconditions (or resume per the shared rules):
   - `git -C LAB rev-parse spike/testbed-agent` = `f00ef57…`;
   - `$TESTBED status` → `no instances`;
   - `docker info` ok;
   - a clean jar exists (else `conduit_build`).
2. Compatibility: on `spike/testbed-agent`, `python3 R validate conduit --project LAB` → `OK`.
3. `git -C LAB switch -c spike/runner-1.1 f00ef57`.
4. `LAB/.claude/testbeds/conduit/testbed.json`:
   - `db.surfaces.sql = {"type": "sql", "engine": "postgres", "service": "postgres", "database": "conduit", "user":
     "conduit"}`;
   - `"redact": [{"name": "jwt", "regex": "eyJ[A-Za-z0-9_-]{1,2048}[.]eyJ[A-Za-z0-9_-]{1,2048}[.][A-Za-z0-9_-]{1,2048}"}]`
     (bounded, no backslash; its width must pass validate's ≤ `PATTERN_WINDOW` rule);
   - notes updated (SQL and RESET lines, RI-12 retry);
   - the `pg` cli surface stays declared, unused.
5. New `LAB/.claude/testbeds/conduit/tools/pgq2sql.py` (stdlib) with `--dry-run` and `--write`. It rewrites
   `{"component": "db", "surface": "pg", "run": ["./pgq", "${instance.id}", SQL, V1..Vn], "expect": {...}, "capture"?}`
   into a `sql` step on the **same component `db`**, with `params: [V1..Vn]` (the `:'pN'` names are unchanged). The
   mapping table (160 steps; observed shapes):

   | pgq expect | sql step |
   |---|---|
   | `exit: 0` + `stdout_regex: ^N\s*$` (N integer) | `query: SQL`, `equals: N` |
   | `^t\s*$` / `^f\s*$` | `equals: true` / `false` |
   | `^<null>\s*$` | `equals: null` |
   | `^A\|B\s*$` (two columns, integers) | `rows: [[A, B]]` |
   | `^$` / empty `stdout_contains: ""` only | no check (`query` only: passes if the query runs) |
   | any other `stdout_regex` R and/or `stdout_contains` C on a one-column result | `query: select t.v, (t.v::text ~ :'pR') as ok[, strpos(t.v::text, :'pC') > 0 as has] from (SQL) as t(v)` with R and C **appended as params** (never spliced into the SQL: a JWT regex with `\.` stays a param value, no backslash in the SQL text); `rows: [{"ok": true[, "has": true]}]` |
   | `capture: {x: {"from": {"stdout_regex": "^(G)"}}}` where G matches the whole trimmed value | the wrapped form above, `capture: {x: {"from": "0.v"}}` (keep `secret`) |
   | `capture` with a partial group, a multi-column regex, or anything not above | listed as **unconverted** |

   `--dry-run` prints `converted: N, unconverted: M` and lists the unconverted ones. Rewrite those by hand with the
   same oracle meaning until `--dry-run` reports `unconverted: 0`.
6. `trace.py`: `effects` counts only surface `pg` as a DB check → also accept `sql` (on the lab branch). The
   `isolation`, `effects`, `companions --complete` and `defects` checks must pass as they did on
   `spike/testbed-agent`. `verdicts` is run on the result and compared with the baseline.
7. `python3 R validate conduit --project LAB` → `OK`; `grep -rl '"./pgq"' LAB/.claude/testbeds/conduit/scenarios` →
   nothing; `python3 tools/trace.py freeze-hash > LAB/findings/freeze-runner-1.1.txt`.
8. Clean baseline (detached, see the long-run rules): `MUT_NOPATCH=1 MUTANTS_RESULTS=LAB/mutants/results-runner-1.1
   FREEZE_FILE=LAB/findings/freeze-runner-1.1.txt MUT_TIMEOUT=3600 bash LAB/mutants/run.sh clean-1.1 --suite-only`.
9. **AC-27 pass rule:** no scenario has verdict `error` and there is no testbed error. Every per-scenario verdict
   difference from the latest clean full run in `findings/suite-log.md` (Run 2, `findings/runs/m2-triage-2/`) is
   explained by one listed cause:
   - (a) `pgq` check now typed;
   - (b) clean retry (RI-12) changed a dirty-retry outcome;
   - (c) seed discipline (RI-13);
   - (d) redaction only (verdict same).
   An unexplained difference → stop, record it, block.
10. Evidence: `TASK/live-acceptance.md` `## AC-27` (commands, run ids, lab commit sha, the diff table with causes,
    the suite time vs 71 s, the `unconverted: 0` output) + `TASK/live/clean-1.1-summary.json` (per-scenario verdicts
    and `known_defects`). Lab commit `[runner-1.1] pgq checks to the sql surface` (scenarios, testbed.json,
    pgq2sql.py, trace.py, freeze file, `mutants/results-runner-1.1/clean-1.1.json`). This repo: `git add -f TASK/live-acceptance.md TASK/live` + commit.
- Check: `git -C /home/yegor/projects/testbed-lab rev-parse spike/testbed-agent | grep -q '^f00ef57' && test -z "$(git -C /home/yegor/projects/testbed-lab status --porcelain)" && ! git -C /home/yegor/projects/testbed-lab grep -q '"./pgq"' spike/runner-1.1 -- .claude/testbeds/conduit/scenarios && grep -q '^## AC-27' /home/yegor/develop/v1rus-claude-plugins/.claude/tasks/testbed-runner-fixes/live-acceptance.md && git -C /home/yegor/develop/v1rus-claude-plugins log -1 --name-only | grep -q 'testbed-runner-fixes/live'`

### S12 — Lab: delete-path deviations, replay m057 and m054 (AC-28)
1. Resume per the shared rules; clean jar + sha256 check first.
2. Convert `art-lifecycle` (deletes a **tagged** article → m057) and `art-delete-effect` (delete path, D-3). Add no
   step and change no oracle `expect`. Iterate on the clean jar:
   1. run the scenario;
   2. at the first failing step `step.N` (record names are **1-based**; JSON `steps[N-1]` is **0-based**), find the
      `findings/defects.md` row for that scenario/step (e.g. D-1, D-3, D-5, D-6, D-14 for steps 13/16/17 of
      `art-lifecycle`);
   3. add `expected-deviation: {defect: "D-n", expect: <the observed answer, as narrow as the row describes>,
      "notes": "defects.md row: <scenario> step.N"}`;
   4. repeat until the scenario ends `pass` with `known_defects`.
   A clean-build failure with **no** defects.md row → stop, record it in the evidence, block (no guessing). The
   `defect-known` tag stays (A-P14).
3. Log both conversions in `findings/suite-log.md` "Scenario changes" (deviation-only, no assertion change). Run
   `trace.py companions --complete` and `defects` → pass. Refresh `findings/freeze-runner-1.1.txt`.
4. Clean build: `python3 R run conduit --project LAB --scenario art-lifecycle --scenario art-delete-effect` → both
   `pass`, `known_defects` non-empty, exit 0.
5. Replays (detached): `MUTANTS_RESULTS=LAB/mutants/results-runner-1.1 FREEZE_FILE=… MUT_TIMEOUT=3600 bash
   LAB/mutants/run.sh m057 --suite-only`, then the same for `m054`. Rebuild the clean jar + sha256 check after each.
6. **AC-28 rule:**
   - m057: `art-lifecycle` verdict `fail` on every attempt (kill).
   - m054: recorded **as is**. Expected surviving, because no frozen scenario deletes a favorited article.
     The evidence proposes the suite change (a scenario that favorites an article and then deletes it; report
     recommendation 5); no suite change is made.
7. Evidence: `TASK/live-acceptance.md` `## AC-28` (conversion summary with defects.md citations, clean verdicts +
   `known_defects`, mutant verdicts and attempts, suite times, run ids) + `TASK/live/m057-summary.json`,
   `TASK/live/m054-summary.json`.
   - Lab commit on `spike/runner-1.1` (scenarios, suite-log, freeze, results).
   - Then `git -C LAB switch spike/testbed-agent` (checkout as found).
   - This repo: `git add -f` evidence + commit.
- Check: `grep -q '^## AC-28' /home/yegor/develop/v1rus-claude-plugins/.claude/tasks/testbed-runner-fixes/live-acceptance.md && test -s /home/yegor/develop/v1rus-claude-plugins/.claude/tasks/testbed-runner-fixes/live/m057-summary.json && test -s /home/yegor/develop/v1rus-claude-plugins/.claude/tasks/testbed-runner-fixes/live/m054-summary.json && git -C /home/yegor/projects/testbed-lab rev-parse spike/testbed-agent | grep -q '^f00ef57' && ! git -C /home/yegor/projects/testbed-lab rev-parse --abbrev-ref 'spike/runner-1.1@{upstream}' 2>/dev/null && git -C /home/yegor/projects/testbed-lab branch --show-current | grep -qx spike/testbed-agent && test -z "$(git -C /home/yegor/projects/testbed-lab status --porcelain)"`

## 8. Risks / open questions; expert-reviewer lenses

- **Verdict order and `attempts[]` consumers.** Scenario verdicts and exit codes keep their 1.0.0 sets.
  `attempts[]` may hold 1..6 entries. With `unclean-retry` or `--retries 0` there is one attempt, so the lab
  `measure.py` kill rule (≥ 2 failing attempts) does not count it. That is why the lab keeps retries = 1 and its
  components are wipeable; `retry: "skipped"` says why. The final attempt feeds `known_defects`/coverage (pinned
  by tests).
- **RI-12 visible change** (§1) can turn a 1.0.0 dirty-retry flaky pass into `fail` on `reset: none` templates.
  This is intended and listed in the release notes.
- **psql.**
  - The lexer is the only client-side barrier against a second statement reaching superuser functions. The
    extended protocol (psql ≥ 16: `\bind … \g`) adds a server-side single-statement guarantee; older psql
    falls back to `\set` interpolation.
  - S5 runs an adversarial parity table against real psql in both modes (`;` chains, comments hiding `;`, dollar
    quotes, `U&`, `:name`/`:"name"`/`:{?name}`, `1 OR 1=1`, `\!`, unterminated quotes, data-modifying CTEs,
    `SET TRANSACTION READ WRITE`).
  - Residual, documented: superuser functions inside one read-only SELECT.
  - `pg_parse` never fails open (no output ≠ zero rows).
- **Row order** follows the inner `ORDER BY` in practice; documented "use ORDER BY".
- **ReDoS.** Bounded width (≤ 8192) and ≤ 200 characters keep pattern cost linear in practice. Patterns are
  trusted template code and run only over capped outputs. `COVERS_RX` separators are unambiguous.
- **Over-redaction.** Field values shorter than 8 characters are not registered; `true`/`null`/ids survive.
  The built-in patterns may hide non-secret `token` fields in evidence (accepted visible change; opt out).
- **Compose `config` shape drift** → not wipeable (fail safe, reason shown).
- **Mission sizing.** S2, S3, S4 and S8 are the largest (~300–450 lines with tests). Split points:
  - S4: lexer/binder units (S4a) vs driver (S4b);
  - S8: patterns/span union (S8a) vs fields/headers/built-ins (S8b).
- **Lab.**
  - Long detached runs; clean-retry resets on ~46 failing scenarios may take the suite from 71 s to tens of
    minutes (recorded as a cost finding).
  - Mutant jar poisoning is guarded by the sha256 rule.
  - One-way doors are listed above.

Unresolved / for the gate: none blocking. Noted:
- (1) the 71 s baseline comes from the red-team review; S11 cites the lab record it finds, or states the source;
- (2) if the conduit image's psql is < 16 (it is 18 today), the `\set` fallback is used and the parity table
  covers it.

Expert-reviewer lenses: **security** (lexer, binding modes, quoting, redaction span union/windows/built-ins,
excerpt), **architecture** (judge/capture split, retry/reset model, `result.json` contract), **performance** (retry
cost, two-tier compile, config cache), **product** (`known-defect` semantics, coverage classes, RI-12 visible change).

## 9. Complexity assessment
Score: 9
Rationale: every layer of a 6k-line runner changes. A new storage engine works through a subprocess protocol with
security-critical lexing and quoting. Redaction changes on every output path. The public format changes
(backward compatible except the intended RI-12 change). Real-Docker tests and a live acceptance run in a second
repo. About 2.5–3k changed lines including tests, in 12 steps. Critical band.

<!-- CHECKPOINT: architecture DONE @ 2026-12-14 (rev 2) -->
<!-- CHECKPOINT: plan DONE @ 2026-12-14 -->
