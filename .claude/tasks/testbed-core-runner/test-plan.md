# Test plan — testbed-core-runner

Revision 2 (2026-12-11): security and architecture review findings folded in (shell argument scheme,
containment and denylist, redaction order, compose env file, process marker, private files, schema
evolution, capabilities, evidence API, test determinism).

## Band: critical (score 9)

No stack profile is available. Test location, framework and doubles follow the repository convention:
`unittest` (stdlib), main module `tests/test_testbed.py`, plus one class in the existing guard test
module `tests/test_git_guard.py`; run by `python3 -m unittest discover -s tests`. The runner is loaded
in-process with `importlib.machinery.SourceFileLoader` (as `tests/test_mission.py` does) for unit cases
and run as `subprocess.run([sys.executable, RUNNER, ...], timeout=...)` for CLI, signal and process
cases. Doubles are real small programs (the demo service, a sleeping child, a fake `docker` script) and
monkeypatched module functions; no mocking library.

## Scope (in / out)

- In: AC-1..AC-17 through the CLI and the functions behind it; the negative and race cases from the
  requirements and both reviews; Python 3.9 compatibility; harness interplay; the new secrets-guard
  pattern.
- Out: Docker in the default run (opt-in only), GUI execution, Windows execution (simulated), a real
  python3.9 interpreter (mirror CI).

## Test infrastructure

- `tb = load_runner()` — `SourceFileLoader("v1rus_testbed", RUNNER)`.
- `SLOW = float(os.environ.get("V1RUS_TESTBED_TEST_SLOW", "1"))`; every timing threshold and subprocess
  timeout in the tests is multiplied by it (slow CI, macOS). The runner never reads it.
- `TestbedCase(unittest.TestCase)` with a `DemoProject` helper:
  - `TemporaryDirectory()` → `<tmp>/proj`; copies `tests/testbed_demo/service` → `proj/service`,
    `tests/testbed_demo/testbeds/*` → `proj/.claude/testbeds/`; creates `proj/scratch/`.
  - `<tmp>/bin/python3` symlink → `sys.executable`; `env()` = `os.environ` minus `V1RUS_TESTBED_*`
    (except `..._TEST_SLOW`) plus `PATH=<tmp>/bin:$PATH`, `CHAT_SECRET=<long secret with / + = " \\>`.
  - `cli(*args, timeout=60*SLOW)`; `template(name)` / `edit_template(name, fn)` /
    `write_scenario(name, rel, obj)` for variants in the temp copy only.
  - `result()`, `report()`, `run_dir()`, `instances()`.
  - Process identity is always asserted as a **(pid, start time) pair** via `tb.proc_start`, never by
    pid alone (a reused pid must not make a test pass).
  - `setUp` saves `signal.getsignal(SIGINT/SIGTERM)`; `tearDown` restores them (in-process `main` installs
    handlers), runs `cli("down", "--all")`, kills any pgid left in an `instance.json` after verifying the
    (pid, start) pair, then cleans up; asserts the repository's own `.claude/testbeds` was not created.
- Speed: demo `ready.timeout` 5 s (never-ready 1 s), `invariants.settle` 20 ms, `kill.grace` 200 ms,
  `wait` ≤ 2 s, polling 50–100 ms; one shared instance per class where possible (`setUpClass` +
  `run --instance`); traffic only on `127.0.0.1`; target default suite < 90 s at `SLOW=1`.
- Python 3.9: tests themselves avoid 3.10+ syntax/APIs (covered by the compat test).

## Units under test

### Validation (`cmd_validate`, `validate_template`, `validate_scenario`)  (tests/test_testbed.py::TestValidate)
- case: demo `chat`, `chat-external`, `chat-never-ready`, `chat-compose` → exit 0, `OK` (AC-1, AC-15).
- case: GUI step in the §9 shape (`do`/`target`/`text`/`wait.visible`) validates; a GUI step with an
  unknown key → exit 4 (A-4).
- case: SQL in the design form (`expect.query` + `params` + `equals|count|rows`; `exec: {sql, params}`)
  validates; the old flat `query:` key → exit 4 (A-4, AC-7).
- edge, sub-test each, exit 4 with the exact `file: path: message` line (AC-1):
  `schema` 2 → "written for a newer runner" (A-5); unknown component type; unknown source key → note
  only; unknown surface type; unknown key; missing link target; link cycle; role on missing component;
  `${port:backend.nope}`; `${var:X}` outside external urls (A1); literal `https://example.test`;
  external url not a whole placeholder; files root `/etc` and `../..`; sql `path` outside project and
  instance; template name `runs`, `drivers`, `.hidden` (A-9); two components with different compose
  files (A-7); `capture` inside a component seed and inside a role seed (A-6); scenario `id` `a/b` or
  `-x`, step `name` with a space (S-4); include `../../outside.json` and an include via a symlink in
  `common/` pointing outside `common/` (S-4, realpath); unknown actor/surface; action key not valid for
  the surface type; include cycle; `as` not a role; `covers: ["ac3"]`; `${` in `expect.query` and in
  `exec.sql`; absolute file `path`; file `path` `.env`, `config/.env.local`, `.git/config`, `id_rsa`,
  `secrets/x`, and anything under `.claude/testbeds/.instances/` (S-3); a placeholder inside single
  quotes in a `shell: true` string (`echo '${x}'`) (S-1); two lanes capturing the same name; a lane
  reading a sibling lane's capture; `vars` default referencing `${other}`; duplicate scenario ids;
  unterminated `${`.
- case: `${env:TOKEN}` in a process `cmd` and in a cli `run` argv → exit 0 with a `warning:` line
  recommending `env` (S-10).
- edge: several problems → one line each, all reported.
- edge: fragments under `scenarios/common/` are validated but never runnable.

### Substitution and shell form (`subst`, `cli_argv`, `shell_cmd`)  (TestSubstitution)
- case: whole placeholder keeps type; embedded placeholders concatenate (AC-6).
- case: `$${x}` → literal `${x}`.
- case: single pass — captured `"${run.id}"` and `--var` `"${env:HOME}"` stay literal (AC-6).
- case: template scope rejects step namespaces; step scope accepts template namespaces.
- case: `${actor.token}` in an include → the `as` role; `${role.bob.token}` → bob.
- edge: undefined → `Undefined`; from an unverified step → `UnverifiedDep`.
- case: `cli_argv("echo ${x}", x="a b; rm -rf /")` → `["echo", "a b; rm -rf /"]` (AC-7).
- case **shell scheme** (S-1): `shell_cmd("echo ${x}")` → (`echo "$V1RUS_ARG_1"`, `{V1RUS_ARG_1: x}`);
  inside double quotes `"pre ${x} post"` → `"pre $V1RUS_ARG_1 post"`; the value never appears in the
  command string.
- case **shell payloads end to end** (S-1): a cli `shell: true` step `printf '%s\n' ${x} > out.txt`
  with `x` set (via `--var`) to each of `$(id)`, `` `id` ``, `'; touch pwned; '`, `" ; touch pwned ; "`,
  `a'b"c`, `$HOME` → `out.txt` contains exactly the literal value and no `pwned` file exists.
- edge: `echo '${x}'` → validate error (single quotes); `echo "${x}"` valid.

### Redaction (`Redactor`, `Out`, evidence writers)  (TestRedaction)
- case: raw, base64 (std/urlsafe, ±padding), `quote`, `quote_plus`, JSON-escaped forms replaced (AC-13).
- case: longest first.
- edge: value < 4 chars not redacted, warning names the variable.
- edge: `${env:}` values are registered too.
- case **redact before truncate** (S-5): a secret straddling the 64 KB tail boundary (log of
  64 KB − 3 bytes of filler after the secret's first half) leaves no partial secret prefix ≥ 4 chars
  in the excerpt; same for a body cut at the 64 KB cap.
- case: invalid UTF-8 bytes around a secret → decoded with `replace`, secret still redacted (S-5).
- case: `Authorization`, `Cookie`, `Set-Cookie`, `Proxy-Authorization` values masked in step logs and
  evidence even when no secret is declared (S-5).
- case: `capture: {"tok": {"from": "json:token", "secret": true}}` → the token is absent from every
  later artefact (S-5).
- case: an exception raised deep in `cmd_run` carrying a secret in its message (patched function) →
  stderr shows a traceback with the secret redacted, exit 2 (S-5).
- case: no inherited stdio (S-5): a process component, a `ready.cmd` and (fake) docker that write a
  secret to their own stdout/stderr → nothing of it reaches the runner's captured stdout/stderr.

### Verdict engine  (TestVerdicts)
- case: scenario priority; retry table; exit-code priority (fail+error+interrupted → 1; error → 2;
  testbed error → 2; interrupted → 2; unverified → 3; pass → 0) (AC-9, AC-10).

### Units  (TestUnits)
- case: `parse_duration`; run id and instance id formats; `order()` with ties by name (AC-2, AC-11).
- case: `safe_name("step.2/login.1")` → `step.2__login.1` (S-4).
- case: the runner's `SECRET_PATH_PATTERNS` contains every regex of `secrets-guard.py` `BLOCKED_PATHS`
  (loaded via SourceFileLoader) (drift guard, S-3).

### Platform identity, marker, locks  (TestProcesses)
- case: `proc_start(os.getpid())` stable; differs for a new child (AC-4).
- edge **pid reuse**: child in its own session, `instance.json` with its pgid and a wrong start →
  `down` removes the instance, the child (same pid, same start) is still alive (AC-4, A5).
- edge **leader gone, marker present**: child with `V1RUS_TESTBED_INSTANCE=<id>` forks a grandchild and
  exits → `down` kills the grandchild (S-7, A5 b).
- edge **leader gone, no marker**: same shape without the marker (or with another instance's id) →
  not signalled, grandchild alive (test kills it) (S-7).
- case: every spawned child (process component, ready cmd, cli step) has `V1RUS_TESTBED_INSTANCE`
  equal to the instance id (cli step prints it) (S-7).
- edge **instance lock**: test holds the flock with a holder file → `down` exit 2 naming the holder;
  `run --instance` exit 2; reaper skips (AC-4).
- case **orphans**: non-kept + dead owner → removed by `down --orphans` and at `up`; kept survives;
  live owner survives (AC-4).
- edge **newer instance schema** (A-5): `instance.json` with `schema: 2` → `status` lists it marked
  "newer runner"; `down <id>` → exit 2 "created by a newer runner"; reaper leaves it; `run --instance` → 2.
- case: Windows simulation — `tb.WINDOWS = True`: `up` → 2 "not supported on Windows yet"; `validate` → 0 (AC-16).

### Private files  (TestPrivateFiles)
- case: instance dir mode `0o700`; `secrets.json`, `instance.json`, `compose.env` mode `0o600`, even with
  umask `0o022` set in the test (S-9).
- case: `instance.json` keeps `--var` values and the external URL unredacted; it has `runner_version`
  and `components.<c>.surfaces.<s> == {"driver": "builtin", "handles": null}` (S-9, A-2, A-5).
- case: no leftover `tmp*` files in the instance dir after `up` (atomic `mkstemp` + replace).

### Ports  (TestPorts)
- case: concurrent `allocate` from two threads never overlaps (AC-2).
- edge **port collision retry**: first probe returns a port the test holds → retry succeeds; second
  forced conflict → exit 2 stage `ready` (AC-2).
- case: ports recorded in `instance.json` before start.

### `up` / `status` / `down` (process + external)  (TestLifecycle)
- case: `up chat` → exit 0, stdout only the id; service on `127.0.0.1:<port>`; role seeds after the
  component seed (AC-2).
- case: two instances side by side, distinct ids/ports/dirs (AC-2).
- case: URLs use `127.0.0.1` (AC-2).
- case: minimal env: dumped env has only base keys + declared + `PYTHONUNBUFFERED` +
  `V1RUS_TESTBED_INSTANCE`; a runner-env marker is absent (AC-3, AC-13).
- case: log in `logs/<c>.log` outside `data/<c>/` (AC-3).
- case: `status` fields (AC-4); `down <id>` / `--label` / `--all` stop and remove, idempotent (AC-4).
- edge never-ready → exit 2 within `3*SLOW` s, names component + `ready`, log tail, nothing left (AC-3).
- edge fast fail on process exit; seed failure stage `seed`; `build` source stage `start` (AC-3).
- edge missing secret → exit 2 naming it (AC-13).
- case external: test-run service + `CHAT_URL`; pass; `down` leaves the test's service alive (AC-3).

### Surfaces  (TestSurfaces)
- http: request/expect/capture/wait; mismatch → fail with expected vs actual; connection refused →
  error; body > 64 KB capped (`/bytes?n=100000`) (AC-7).
- cli: argv, string, shell (see payload cases); not found → error; timeout 300 ms → fail and the whole
  group (incl. grandchild, checked by (pid, start)) is dead (AC-7, A8); expect/capture forms.
- files: write with parents, UTF-8 round trip, read capture, exists/not exists, contains, equals (AC-7).
- files edge **traversal**: runtime-built `../escape.txt` → error, nothing written outside (AC-7).
- files edge **symlink**: a symlink inside the root pointing outside → error; a symlink as the final
  component pointing inside the root → error too (`O_NOFOLLOW`) (S-10).
- files edge **swap check**: patch `os.path.realpath` to return a different file than the opened fd →
  `fstat` mismatch → error (S-10).
- files edge **denylist at run time**: runtime-built paths `.env`, `.git/HEAD`, and the instance's own
  `secrets.json` via a root of `${dir:backend}/..` (rejected by containment or denylist) → error, file
  untouched (S-3).
- logs: `wait` after the scenario start offset only; `absent` evaluated at the end (AC-7).
- sql: `exec` + `expect.query` with params; `equals` scalar, `rows`, `count`, `empty`; capture (AC-7).
- sql edge **missing file** → error, file not created (AC-7).
- sql edge **URI escaping** (S-3): DB file named `a?mode=rwc#x%41.db` inside the data dir → opened
  correctly read-only; a missing `b?mode=rwc.db` is not created.
- sql edge **containment**: runtime-built path outside project/instance → error (S-3).
- sql edge locked DB → error; `'; drop table` via params stored verbatim (AC-7).

### Timeline, includes, lanes  (TestTimeline)
- case include for two roles → distinct tokens, `GET /me` per role (AC-6); nested include (AC-6).
- case parallel → step names `step.N.alice.1`, captures of both lanes visible after join (AC-6, AC-12).
- edge lane-local captures (validate) and one failing lane → the rest `not reached`, the other lane
  completed (AC-6).
- case setup before steps; setup fail phase `setup`; not-reached after fail; unverified continues;
  checkpoint recorded (AC-9).
- case: evidence of an include child lives in `steps/step.2__login.1/` (S-4, A-8).

### Conditions and capabilities  (TestConditions)
- case kill-restart → pass, data kept; process group identity changes (new (pid, start)) (AC-8).
- case killed-call → fail "component killed by this scenario" (AC-8).
- case capability → `capability missing: network`, `... clock`, and a GUI cap (`gui.tap` or the named
  cap); kill on external → `capability missing: kill` (AC-8, A-3).
- case: manifest `surfaces` lists `chat.web` (GUI variant) with `missing` non-empty and http surfaces
  with `missing: []` (A-3).
- case unverified → judgement / no driver / dependent step unverified (AC-8).
- edge `signal: "SIGKILL"` honoured.

### Reset, retry, flaky  (TestResetRetry)
- case second scenario sees wiped data, role seeds re-ran (AC-11); dependents restarted (A6); a killed
  component is back; reset order trace (AC-11).
- case: `surface.reset()` and `open()` called around a reset (spy surface patched into the module's
  surface registry) (A-2).
- case flaky-once → pass + flaky, 2 attempts, ledger entry; second run report counts 1 earlier (AC-10).
- case product-failure → 2 attempts, fail, exit 1; errored scenario not retried (AC-10).
- race: two subprocesses append 20× each → 40 valid entries (AC-10).
- edge reset failure (`--refuse-restart-flag`, flag written by a `files` step) → rest `not reached`,
  `testbed_error`, exit 2 or 1 (AC-9).
- case `instance.json.runs` is incremented at run start (visible while the run is in progress); a
  second `run --instance` resets before its first scenario (A7, A-10).

### Invariants  (TestInvariants)
- case 5xx → fail `invariant: 5xx`; expected 500 → pass; polling through 500s → pass (AC-17).
- case log suspect; `log_errors_fail: true` → fail; kill/restart window ignored; parallel attribution;
  5xx in role seed → `up` exit 2 stage `seed`; switches off per step and component (AC-17).
- case **settle only on growth** (perf): a scenario of 20 steps that produce no log lines with
  `settle: "500ms"` runs in < `2*SLOW` s total; a step that logs does wait the settle (duration ≥ 0.5 s).

### Evidence, outputs, pruning  (TestEvidence)
- case run dir name; manifest fields incl. `surfaces`, `validate_warnings`, `secret_warnings` (AC-12).
- case passed attempt keeps only `steps.jsonl`; failed keeps `steps/<name>/` and `logs/` ≤ 64 KB (AC-12).
- case `.gitignore` files (AC-12).
- case **cap policy** (A-8): tiny `V1RUS_TESTBED_MAX_EVIDENCE_MB`, one large text body and one adopted
  binary file → text truncated (listed in `truncated`), binary deleted (listed in `deleted`).
- case `adopt(path, "text")` redacts on adoption; `adopt(path, "binary")` copies bytes unchanged.
- case pruning with a held lock and a stale lock (AC-12).
- case `result.json` / `report.md` content; `up` failure inside `run` → `testbed_error`; `--out`; stdout
  exactly 3 lines (AC-14).
- case **end-to-end redaction**: `/echo-secret` (body, `Set-Cookie`, log) in a failing scenario; walk
  every file under `runs/` and stdout/stderr for all encoded forms; raw instance log with `--keep` may
  contain it (documented exception) (AC-13).

### `run` CLI  (TestRunCli)
- invalid scenario → 4, nothing started; unknown `--scenario` / empty `--tags` → 4; `--tags demo-pass`
  → 0; temp instance removed / `--keep` kept; `--instance` reuse; `--var` override; unverified-only → 3 (AC-5, AC-9).

### Interruption  (TestInterrupt, subprocesses)
- SIGINT during a long `wait` → exit 2 within `5*SLOW` s, `interrupted`, current step error, rest not
  reached, no instance process alive ((pid, start) checked), instance dir gone (AC-9).
- double SIGINT; SIGTERM; earlier product failure + interrupt → 1; SIGINT during `parallel` → 2 (AC-9).

### Compose  (TestCompose)
- default run, fake `docker` on `PATH` logging argv + env (AC-3, S-6):
  - exact command lines `compose -p <id> -f <abs file> --env-file <instance>/compose.env up -d <services>`;
    the env file holds the allocated `CHAT_PORT`; the docker CLI env has no runner-only variables.
  - a project-level `.env` with `CHAT_PORT=1` next to the compose file is not used (value from the
    env file wins; the fake asserts `--env-file` was passed).
  - fake `config --format json` with a port published on `0.0.0.0` → `up` warns on stderr and in the
    manifest `notes`; the config JSON appears in no file and no output (S-6).
  - `down -v --remove-orphans` on teardown; docker missing → exit 2 stage `start` with an install hint.
- opt-in `V1RUS_TESTBED_DOCKER_TESTS=1` (`skipUnless`): `run chat-compose` passes; the port is bound on
  `127.0.0.1` only (`docker port` output); project gone after the run; kill/restart and reset work; two
  instances get different host ports (AC-2, AC-3, AC-8, AC-11, AC-15).

### Harness interplay and the guard pattern
- `TestHarness` (test_testbed.py): the agent's Bash command running the runner passes
  `secrets-guard.py` and `git-guard.py` (resolved details).
- `SecretsGuardTest` (**tests/test_git_guard.py**, S-8): `Read`/`Edit` events on
  `<p>/.claude/testbeds/.instances/chat-1a2b3c4d/secrets.json`, `.../instance.json`,
  `.../logs/backend.log` → exit 2 "BLOCKED"; `<p>/.claude/testbeds/runs/<id>/result.json` and
  `<p>/.claude/testbeds/chat/testbed.json` → exit 0; Windows-style backslash path blocked too.

### Python 3.9 and packaging  (TestCompat)
- `ast.parse(..., feature_version=(3, 9))` for the runner, `chat.py`, `test_testbed.py` (AC-16).
- grep for 3.10+ APIs (`zip(strict=`, `process_group=`, `datetime.UTC`, `tomllib`, `ExceptionGroup`,
  `except*`, `itertools.pairwise`, `bisect key=`, `dataclass(slots=|kw_only=`, `typing.Self`,
  `StrEnum`, `hashlib.file_digest`, `TaskGroup`, `root_dir=`, `autocommit=`, `sys.orig_argv`,
  `aiter(`/`anext(`, `bit_count`, `match` statements, `X | Y` annotations without the future import) (AC-16).
- stdlib-only imports (allow-list); shebang + executable bit; docstring contains the trust model
  ("templates and scenarios are code") (AC-16, S-2).
- `plugin.json` version > `6.6.0`; README mentions `scripts/v1rus-testbed` (AC-16).

## Fakes / fixtures

- reuse: loader and env scrubbing from `tests/test_mission.py`; `run_hook` shape from `TestHooks`;
  `repo()` helper and event shape from `tests/test_git_guard.py`.
- new: `tests/testbed_demo/` (service with `--host`, `--refuse-restart-flag`, `/echo-secret` with
  `Set-Cookie`, `/bytes`, `/flappy`; templates; scenarios; compose file bound to 127.0.0.1).
- new: `DemoProject` helper (temp project, python3 shim, env, CLI wrapper, variants, signal restore,
  `SLOW` multiplier, (pid, start) assertions).
- new: fake `docker` script per test (argv + env log, canned `ps`/`config --format json` answers).
- new: child-process helper (sleeping child, optional grandchild, optional marker env).
- new: spy `Surface` subclass registered by patching the module's surface table (reset/open/close calls).

## Out of scope

- Real python3.9 run, Windows execution, GUI drivers, `act`, snapshots, build/image sources,
  provisioning ladder, agent/skill/command behaviour, Docker in the default suite.

<!-- CHECKPOINT: test-plan DONE @ 2026-12-11 -->
