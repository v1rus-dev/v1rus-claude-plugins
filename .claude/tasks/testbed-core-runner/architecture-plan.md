# Architecture plan — testbed-core-runner

Revision 2 (2026-12-11): security review (findings S-1..S-10) and architecture review (A-1..A-10, plus
one performance note) folded in; all adopted. `requirements.md` AC-7 and AC-16 were reworded to match.

## 1. Summary & assumptions

Slice 1 of the testbed design: one new stdlib-only Python CLI, `plugins/v1rus-core/scripts/v1rus-testbed`,
that validates a `testbed.json` template and JSON scenarios, brings up isolated instances (sources
`process`, `compose`, `external`), runs scenarios through the backend surfaces `http`, `cli`, `files`,
`logs`, `sql`, and writes verdicts, evidence, `result.json` and `report.md`. Plus a demo project
(`tests/testbed_demo/`), the test module `tests/test_testbed.py`, one extra blocked-path pattern in
`hooks/secrets-guard.py` (S-8), a minor bump of `v1rus-core` and one README row. No new agent, skill,
command or hook; no charter change.

**No stack profile was available** (Python plugin tooling has none). Vocabulary, layout and test
conventions are derived from `CLAUDE.md`, `docs/CONVENTIONS.md`, `plugins/v1rus-core/scripts/v1rus-mission`
(single-file stdlib CLI: banner-commented sections, argparse sub-commands with `fn=`, `write_json`
atomic replace, `fcntl` locks with a Windows fallback, `start_new_session` process groups,
`pid_alive`) and `tests/test_mission.py` (script loaded via `SourceFileLoader`, temp projects, fakes
through env, `subprocess.run([sys.executable, RUNNER, ...])` with a timeout). Sections 3–6 use this
project's own vocabulary (on-disk formats, core model, CLI/outputs, wiring) instead of a stack profile's.

### Trust model (S-2; also in the script docstring)

- Templates and scenarios are **code**: `up` and `run` execute the commands they name with the user's
  rights. Running a testbed equals running project code; review a template like a build script.
- The harness guards (`secrets-guard.py`, `git-guard.py`) see only the agent's command that starts the
  runner, never the runner's child processes. The runner's own containment (minimal env, path
  checks, redaction) is the only protection inside a run.
- Evidence (HTTP bodies, logs, stdout) is **untrusted data** for any agent that reads it: it is
  product output and may contain text shaped like instructions.
- Slice 4 (agent-authored templates by `testbed-builder`) will need an approval gate before a new or
  changed template is run; noted here so slice 4 does not ship without it.

### Commits (A-1)

Implementation lands as **one `feat` commit at the end of development**, made by the orchestrator;
subagents never commit. The single `6.6.0 → 6.7.0` bump of `v1rus-core` (script, README, secrets-guard
pattern) lands in that commit. The parts in §7 are implementation order, not commits.

### Assumptions

The contract is `requirements.md` (AC-1..AC-17, its ASSUMPTION/DECISION lines and "Resolved details").
Where it leaves a choice open:

- ASSUMPTION A1 (`${var:}` vs AC-6): AC-1 allows external URLs through `${var:NAME}`, AC-6 lists `${var:}`
  only for scenarios. Resolution: `${var:NAME}` is the `--var K=V` run argument namespace. In a template it
  is allowed **only** inside `source.external.urls` values; `up` and `run` both accept `--var`. `up`
  stores the `--var` values it used in `instance.json` (`vars`) so `run --instance` resolves the same
  external URLs.
- ASSUMPTION A2 (`--var` vs scenario `vars`): scenario `vars` are defaults; `--var K=V` overrides the
  default of `K`. `${K}` reads the effective value; `${var:K}` reads only the `--var` value (undefined →
  error). Defaults are expanded once at attempt start and may not reference `${<name>}` of other vars
  (validate error); `--var` values are never expanded (single pass).
- ASSUMPTION A3 (captures): a `capture` in a top-level step writes a scenario variable (`${name}`); a
  `capture` inside an `include` writes the variable of the `as` role. Role variables start every
  attempt from the template's role `vars`. A `capture` inside a component or role **seed** is a
  validate error in slice 1 (A-6).
- ASSUMPTION A4 (who keeps an instance alive): an instance created by `up` is `kept: true`; an instance
  created by `run` is `kept: false`, owned by the runner (pid + start time) until `--keep` flips it to
  kept. Only non-kept instances whose owner is gone are orphans.
- ASSUMPTION A5 (process-group identity, with S-7): every child gets `V1RUS_TESTBED_INSTANCE=<id>` in
  its env. A group is signalled only if (a) its leader is alive and its recorded (pid, start time)
  matches, or (b) its leader is gone, `killpg(pgid, 0)` succeeds **and** at least one member carries the
  marker `V1RUS_TESTBED_INSTANCE=<this id>` (Linux `/proc/<pid>/environ`; macOS `ps eww -o pid=,command= -g <pgid>`).
  No marker found → never signalled. A live leader with a different start time is never signalled.
- ASSUMPTION A6 (reset of dependents): dependents pulled into a reset by AC-11 are restarted (stop,
  start, ready); they are wiped and re-seeded only when their own `reset` is `restart`. A dead or
  `killed` component is always restarted (without wipe if its `reset` is `none`). `external`
  components are never touched.
- ASSUMPTION A7 (`run --instance` and reset): `instance.json.runs` is incremented **at run start**
  (A-10). With `--instance` the first scenario runs without a reset unless `runs` was already > 0
  before this run; resets between scenarios apply as for a temporary instance.
- ASSUMPTION A8 (cli timeout): a `cli` step that times out is `fail` ("timed out after Ns"); a command
  that cannot be started is `error`.
- ASSUMPTION A9 (http connection errors while `wait` polls): polling continues through connection
  errors; if the last poll before the timeout was a connection error the step is `error`, else `fail`.
- ASSUMPTION A10 (compose, A-7): slice 1 allows **one compose file per instance**; two components naming
  different files is a validate error. A component owning all services of that file is reset with
  `down -v` + `up -d`; one of several components on the file is reset with `rm -s -f -v <services>` +
  `up -d <services>` (named volumes not wiped — manifest note). Teardown ends with `down -v --remove-orphans`.
- ASSUMPTION A11 (extra ports): a component may declare `"ports": ["pg", ...]`; `${port:c.p}` accepts a
  surface name or a declared port name.
- ASSUMPTION A12 (test knobs): `V1RUS_TESTBED_KEEP_RUNS` (AC-12) and `V1RUS_TESTBED_MAX_EVIDENCE_MB`
  are env overrides; settle, kill grace and readiness timeout are template/step fields. No test-only
  code paths in the runner (the test timing multiplier `V1RUS_TESTBED_TEST_SLOW` is read only by tests).
- ASSUMPTION A13 (demo location): demo templates live in `tests/testbed_demo/testbeds/<name>/`, the
  service in `tests/testbed_demo/service/`; tests copy them into `<tmp>/proj/.claude/testbeds/` and
  `<tmp>/proj/service/`. The demo runs `["python3", "chat.py", ...]`; tests put a `python3` symlink to
  `sys.executable` first on `PATH`.
- ASSUMPTION A14 (S-8 guard scope): the new secrets-guard pattern blocks the agent's file tools on
  instance `secrets.json`, `instance.json` and `logs/`; agents read instance state through
  `v1rus-testbed status`. Bash commands are screened only by the existing `BLOCKED_BASH` patterns.

## 2. Existing code audit (reuse vs. new)

- `plugins/v1rus-core/scripts/v1rus-mission` — **pattern source, not imported** (no shared module in
  `scripts/`). Adapt: `write_json` (here via `tempfile.mkstemp` in the target dir for 0600 files),
  `pid_alive` (POSIX branch), the `fcntl` fallback, `start_new_session=True`, `main()` argparse layout,
  the `.gitignore` (`*`) writer, banner comments `# ---- <section>`.
- `tests/test_mission.py` — **pattern source**: `SourceFileLoader` loader, `TemporaryDirectory` in
  `setUp`, env-driven fakes, `subprocess.run(..., timeout=...)`; `TestHooks.run_hook` shape.
- `plugins/v1rus-core/hooks/secrets-guard.py` — **modified** (S-8): one `BLOCKED_PATHS` regex
  `(^|[/\\])\.claude[/\\]testbeds[/\\]\.instances[/\\][^/\\]+[/\\](secrets\.json$|instance\.json$|logs([/\\]|$))`.
  Its `BLOCKED_PATHS` list is also the source of the runner's file denylist (S-3): the runner keeps a
  **copied** list (no cross-file import; a test asserts the runner's list contains every guard pattern).
- `hooks/git-guard.py` — reused as-is in the harness-interplay test.
- `tests/test_git_guard.py` — the existing guard test module; gets a `SecretsGuardTest` class
  (there is no dedicated secrets-guard test file; `test_build_targets.py` only exercises it through
  the Codex adapter).
- `scripts/check-plugins.py::check_python_floor` — already covers the new script (shebang scan with
  `feature_version=(3, 9)`). The test module adds the API grep and parses demo + tests.
- `scripts/build-targets.py` — copies `scripts/` and hooks generically; `test_hook_scripts_are_byte_identical_copies`
  keeps passing because copies are regenerated, nothing to change.
- `plugins/v1rus-core/README.md` — one row in "What it contains"; the secrets-guard row gains a
  half-sentence about testbed instance files.
- `plugins/v1rus-core/.claude-plugin/plugin.json` — `6.6.0` → `6.7.0`.
- `docs/CONVENTIONS.md` — one layout line for `scripts/v1rus-testbed`.

## 3. Data formats on disk

JSON is written with `indent=2, ensure_ascii=False`, atomically. Evidence and run outputs pass the
redactor (§4.6); `instance.json` and `secrets.json` do not (S-9). Paths relative to
`<project>/.claude/testbeds/`.

**Schema evolution (A-5).** Every file has `"schema": 1`; within schema 1 only additive changes;
readers ignore unknown keys. Template or scenario with a newer schema → exit 4 "written for a newer
runner". Instance with a newer schema → `status` shows it (marked "newer runner"); `down`, the reaper
and `run --instance` refuse with exit 2 "created by a newer runner".

### 3.1 Template `<name>/testbed.json` (schema 1)

```
{ "schema": 1, "name": "chat", "notes": "...",
  "components": {
    "<c>": {
      "type": "service" | "store" | "worker" | "tool" | "app" | "web",
      "source": {"process": {"cmd": [argv] | "string", "cwd": "<rel to template dir>"}}
              | {"compose": {"file": "<rel>", "services": ["..."], "env": {"K": "..."}}}       one file per instance (A10)
              | {"external": {"urls": {"<surface>": "${env:NAME}" | "${var:NAME}"}}}
              | {"<other>": ...}            -> validate note; up exit 2, stage start, "source not supported by this runner version"
      "env": {"K": "str" | {"secret": "NAME"}},
      "ports": ["<extra port name>"],
      "surfaces": {"<s>": {"type": "http"} | {"type": "cli", "cwd": "..."} | {"type": "files", "root": "..."}
                          | {"type": "logs"} | {"type": "sql", "path": "..."} | {"type": "mobile-gui" | "web-gui", ...}},
      "ready": {"http": "/health" | {"surface": "api", "path": "/health"}, "tcp": "<surface|port>",
                "log": "<regex>", "sql": "<select>", "cmd": [argv], "compose": true, "timeout": "30s"},
      "links": ["<c>"],
      "seed": [<step>...],                  step envelope, component scope, no `capture` (A3)
      "reset": "restart" | "none",
      "invariants": {"enabled": true, "http_5xx": true, "log_errors": "Traceback|FATAL|panic:",
                     "log_errors_fail": false, "settle": "200ms"},
      "notes": "..." } },
  "roles": {"<r>": {"component": "<c>", "vars": {"k": "v" | {"secret": "NAME"}}, "seed": [<step>...], "notes": ""}} }
```

- `name` matches `^[a-z0-9][a-z0-9-]*$` and is not `runs` or `drivers` (A-9; names starting with `.`
  fail the pattern and get the explicit message "reserved").
- Template namespaces: `${env:}`, `${port:c.s}`, `${url:c.s}`, `${dir:c}`, `${instance.id}`; `${var:}`
  only in `external.urls` (A1). Seeds are step-scoped (§4.2).
- validate **warns** (not an error) when `${env:}` or a `{"secret"}`-backed value appears in a process
  `cmd`, `ready.cmd` or a cli `run` argv: argv is visible in `ps`; the warning recommends `env` (S-10).

### 3.2 Scenario and fragment

```
scenario: {"schema": 1, "id": "chat-send", "title": "...", "covers": ["AC-3"], "tags": ["smoke"],
           "testbed": "chat", "vars": {"text": "hello ${run.id}", "pw": {"secret": "NAME"}},
           "setup": [<step>...], "steps": [<step>...], "notes": ""}
fragment (scenarios/common/*.json): {"schema": 1, "id": "login", "steps": [<step>...], "notes": ""}
```

- Scenario `id`, fragment `id` and step `name` match `^[A-Za-z0-9][A-Za-z0-9._-]*$` (S-4). Derived
  file names replace `/` (from include nesting) with `__`.
- `include` paths are resolved with `realpath` and must lie inside `realpath(<template>/scenarios/common/)` (S-4).

**One step envelope (A-4)** for every surface step:

```
{ "actor": "<role>" | "component": "<c>", "surface": "<s>",
  <action>,                                   exactly one action key, per surface type (table)
  "expect"?: {...}, "capture"?: {"<var>": <selector> | {"from": <selector>, "secret": true}},
  "wait"?: true | "<dur>", "timeout"?: "<dur>", "name"?: "<id>", "invariants"?: false, "notes"?: "" }
```

| Surface type | Action key | `expect` keys | `capture` selectors |
|---|---|---|---|
| http | `request: {method, path, query?, headers?, json? \| body?}` | `status`, `json: [{path, equals\|contains\|exists}]`, `body_contains` | `json:<path>`, `header:<H>`, `status`, `body` |
| cli | `run: [argv] \| "string"`, `shell?`, `stdin?`, `env?` | `exit`, `stdout_contains`, `stdout_regex`, `stderr_contains`, `stderr_regex` | `stdout`, `{stdout_regex}` |
| files | `path` + one of `write: "<text>"` / `read: true` / (none → expect only) | `exists`, `contains`, `equals` | `content` (with `read`) |
| logs | none (expect / wait only) | `present: "<regex>"`, `absent: "<regex>"` (end of scenario); `wait: {regex, timeout?}` | — |
| sql | `exec: {sql, params?}`, or none with `expect.query` | `query`, `params`, `equals` (scalar = first cell) \| `rows` \| `count` \| `empty` | `<row>.<col\|index>` from `expect.query` result |
| mobile-gui, web-gui | §9 vocabulary by shape only: `do` (`tap`, `type`, …), `target` (`id`/`text`/`label`/`coords`), `text`, `wait: {visible: {...}}` | — | — | verdict always `unverified: capability missing: ...` |

SQL text (`exec.sql`, `expect.query`) must not contain `${` (validate); values only through `params`.
JSON paths are dotted with integer segments for lists (`messages.0.text`).

Non-surface steps: `{kill: "<c>", signal?, grace?}`, `{restart: "<c>"}`, `{network|clock|background: ...}`,
`{judge: "<criterion>", actor?}`, `{native: {...}, capture?}`, `{checkpoint: "<name>"}`,
`{include: "common/<f>.json", as: "<role>"}`, `{parallel: {"<lane>": [<step>...]}}`; all accept `name`, `notes`.

### 3.3 Instance `.instances/<id>/` (id `<testbed>-<8 hex>`, dir mode 0700)

```
instance.json   mode 0600, NOT redacted (keeps --var values and external URLs for run --instance)
                {"schema": 1, "runner_version", "id", "testbed", "template": "<abs path>", "template_hash",
                 "label", "kept", "created", "created_ts", "owner": {"pid", "start"} | null,
                 "state": "starting" | "up" | "stopping" | "failed", "runs": int, "vars": {...},
                 "ports": {"<c>.<s>": int},
                 "compose": {"project": "<id>", "file": "<abs>", "env_file": "compose.env"} | null,
                 "components": {"<c>": {"source": "process|compose|external", "state": "up|killed|stopped|failed",
                     "pgid", "start", "log": "logs/<c>.log", "log_offset", "data": "data/<c>",
                     "services": [...], "containers": [...], "follower": {"pgid", "start"} | null,
                     "urls": {"<s>": "..."},
                     "surfaces": {"<s>": {"driver": "builtin", "handles": null}} }}}      (A-2)
secrets.json    mode 0600, NOT redacted: {"values": {NAME: value}, "env_values": {NAME: value}}
compose.env     mode 0600: generated env file passed with --env-file (S-6)
lock, lock.json flock target and holder {"pid", "start", "command", "since"}
data/<c>/       component data dir (wiped on reset)
logs/<c>.log    raw component output (not redacted; deleted on down; blocked for agent file tools by S-8)
.instances/.gitignore = "*"; .instances/registry.lock = project-wide lock for ports and creation
```

All 0600 files are written by `write_private(path, data)`: `tempfile.mkstemp(dir=<target dir>)`
(created 0600), write, `fsync`, `os.replace` (S-9). Instance dirs `os.makedirs(..., mode=0o700)` plus an
explicit `chmod` (umask-proof).

### 3.4 Runs `runs/<run-id>/` (run id `YYYYMMDD-HHMMSS-<6 hex>`)

```
run.lock        flock held for the whole run
manifest.json   {"schema": 1, "runner_version", "run_id", "started", "finished", "python", "platform",
                 "testbed", "template", "template_hash", "scenario_hashes", "instance", "label", "temporary",
                 "selection", "vars" (redacted), "components": {c: {"source", "ports", "urls", "capabilities"}},
                 "surfaces": {"c.s": {"driver": "builtin", "missing": [caps]}},          (A-3)
                 "timings", "secret_warnings", "validate_warnings",
                 "evidence": {"total_bytes", "cap_bytes", "truncated": [...], "deleted": [...]}, "notes"}
<scenario>/attempt-<n>/steps.jsonl
<scenario>/attempt-<n>/steps/<step-file-name>/      step_dir(step): http.json, sql.json, cli.json, files.json, adopted files
<scenario>/attempt-<n>/logs/<c>.log                 redacted tail of the scenario window (dropped on pass)
up/<c>.log      redacted log tail when up/reset failed
result.json, report.md
runs/flaky.json, runs/flaky.lock, runs/.gitignore = "*"
```

Step log line and `result.json` as in revision 1: step `name`, `phase`, `lane`, `actor`, `component`,
`surface`, `kind`, `verdict` (`pass|fail|unverified|error|not reached`), `reason`, `started`,
`duration_ms`, `action` (redacted; sensitive headers masked), `evidence` (paths), `suspects`.
`result.json`: `schema`, `run_id`, `verdict` (`PASS|FAIL|ERROR|PARTIAL|INVALID`), `exit_code`, `testbed`,
`instance`, `interrupted`, `testbed_error {component, stage, message, log}`, `scenarios[{id, title, covers,
verdict, flaky, attempts[{n, verdict, dir, steps[{name, phase, verdict, reason, evidence}]}]}]`,
`suspects`, `counts`, `paths`.

## 4. Core model

Script sections in file order (`# ---- <name>` banners). Target 3200–4000 lines. No module-level mutable
state besides constants: every command builds a `Ctx` (paths, redactor, cancel event, clock, output) so
in-process tests can call `main([...])` repeatedly.

| # | Section | Contents | ACs |
|---|---|---|---|
| S1 | header | docstring: usage, exit codes, **trust model** (§1); imports; `fcntl` fallback; `WINDOWS`, `RUNNER_VERSION`, `SCHEMA = 1`, exit constants, `DEFAULTS`, `PORT_CONFLICT_RX`, `DEFAULT_LOG_ERRORS`, `ID_RX`, `SECRET_PATH_PATTERNS` (copy of secrets-guard `BLOCKED_PATHS` + `.instances/`), `SENSITIVE_HEADERS` (`authorization`, `cookie`, `set-cookie`, `proxy-authorization`) | AC-16 |
| S2 | utils | `parse_duration`, `iso_now`, ids, `sha256_file`, `write_json`, `write_private` (S-9), `Lock` (flock + holder), `Clock`, `safe_name(step_name)` (`/` → `__`) | AC-4, AC-12 |
| S3 | redaction | `Redactor`: forms raw, base64 std/urlsafe ± padding, `quote`, `quote_plus`, JSON-escaped; values < 4 chars skipped with a warning; longest-first alternation; `max_len` (longest form). Rules (S-5): redact **before** any truncation or tail; `tail(text, n)` takes `n + max_len` bytes, redacts, then cuts to `n`; bytes decoded with `errors="replace"` before redaction; `mask_headers(h)` masks `SENSITIVE_HEADERS` values regardless of secrets; `Out` wraps every print | AC-13 |
| S4 | substitution | tokenizer (`$${` → literal `${`), `Scope` (template vs step), `subst` single pass, whole placeholder keeps type, `placeholders` static scan, `Undefined` / `UnverifiedDep`; `cli_argv(raw, scope)` (shlex split before substitution); **`shell_cmd(raw, scope) -> (cmd, env)`** (S-1): each placeholder replaced by `"$V1RUS_ARG_<n>"` (double-quoted reference), values returned as `{V1RUS_ARG_<n>: str(value)}` for the child env; a placeholder inside a single-quoted region (tracked by a small quote-state scanner) → validate error | AC-6, AC-7 |
| S5 | loading & validation | `Locations`; loaders; `Problem(file, path, msg)` and `Warning`; key tables; `validate_template` (schema/newer schema, name pattern + reserved names, types, unknown keys, links, link cycle, roles, placeholder refs, namespaces per field, external urls, literal-host regex, files root / cli cwd / sql path rules, process cwd inside project, one compose file, no `capture` in seeds, argv secret warning, unsupported source note); `validate_scenario` (ids/names pattern, `covers`, testbed match, actor/component/surface exist, action key valid for the surface type via its `actions` table, includes via realpath inside `scenarios/common/`, include cycles, `as` is a role, no `${` in SQL, literal `..`/absolute/denylisted file paths, single-quoted placeholders in shell strings, `vars` defaults, lane capture conflicts and sibling-lane references, duplicate ids); `expand(steps)` → `Planned` tree | AC-1, AC-6 |
| S6 | platform | `proc_start(pid)`, `pid_alive`, `group_alive`, `group_has_marker(pgid, id)` (Linux: scan `/proc/*/stat` for members of pgid, read `/proc/<pid>/environ`; macOS: `ps eww -o pid=,pgid=,command=`), `may_signal(rec, instance_id)` (A5), `signal_group`, `stop_group`, `owner_record`, `owner_alive`, `child_env(extra, instance_id)` = base keys + `PYTHONUNBUFFERED=1` + `V1RUS_TESTBED_INSTANCE` + declared; `compose_cli_env` adds `DOCKER_*`, `XDG_RUNTIME_DIR`, `COMPOSE_*` minus `COMPOSE_FILE`/`COMPOSE_PROJECT_NAME`/`COMPOSE_ENV_FILES`; `spawn(...)` helper: always `stdin=DEVNULL`, stdout/stderr to a file or `PIPE`, **never inherited** (S-5) | AC-3, AC-4, AC-13, AC-16 |
| S7 | registry | `Instance` (paths, load/save via `write_private`, lock, holder, schema guard A-5), `list_instances`, `is_orphan`, `PortRegistry.allocate/release` under `registry.lock` | AC-2, AC-4 |
| S8 | sources | `Source` interface: `capabilities` (static set, A-3), `start`, `alive`, `exited_reason`, `stop`, `wipe`, `kill`, `restart`, `record`. `ProcessSource` caps `{lifecycle, kill, restart, logs, data_dir}`; `ComposeSource` same set, implemented with `docker compose -p <id> -f <file> --env-file <instance>/compose.env ...` (S-6; the env file holds the substituted `compose.env` + allocated port vars + component env; no implicit project `.env` because `--env-file` is explicit and the cwd is the instance dir), log follower, `kill -s`, `stop`/`start`, reset per A10; after `up` runs `docker compose config --format json` captured in memory, checks `ports[].host_ip` of published ports and adds a warning (stderr + manifest `notes`, the config itself never printed or stored) when a port is published without `127.0.0.1`; docker missing → stage start with install hint. `ExternalSource` caps `{}` (no lifecycle). `UnsupportedSource` | AC-3, AC-8, AC-11 |
| S9 | readiness | `wait_ready`: `http`, `tcp`, `log`, `sql` (`mode=ro`, escaped URI), `cmd` (via `spawn`, output to PIPE, discarded except a redacted tail on failure), `compose` health; fail fast; port-conflict flag | AC-3 |
| S10 | testbed runtime | `Testbed`: `order()`; `up()` walks **source + surfaces** of each component (`source.start` → `wait_ready` → `surface.open(rt, roles)` for each surface → seeds); `down()` reverse (`surface.close()` then `source.stop`), idempotent; `reset()` per AC-11/A6 calling `surface.reset()` after the restart; `TestbedError(component, stage, message, log_tail)` | AC-2, AC-3, AC-11 |
| S11 | surfaces | `Surface` interface (A-2): `type`, `capabilities` (static set), `actions` (action keys and expect keys accepted — drives validate), `open(rt, roles)`, `reset()`, `close()` (no-ops for backend surfaces), `execute(step, scope) -> StepResult`. Implementations: `HttpSurface` caps `{http.request, http.wait}`; `CliSurface` `{cli.run, cli.shell}` (argv form; shell form = `["/bin/sh", "-c", cmd]` with the `V1RUS_ARG_n` env, S-1; own session; cancel-aware wait; group kill on timeout); `FilesSurface` `{files.read, files.write, files.wait}` (S-3, S-10: reject absolute and denylisted paths; `realpath(join(root, p))` inside `realpath(root)`; root inside instance or project and never under `.instances/` of another instance; open with `os.open(..., O_NOFOLLOW | O_CLOEXEC)` (+ `O_CREAT` for write, parents created after their realpath check), then `fstat` and compare `st_dev/st_ino` with `os.stat(realpath)`; mismatch → error); `LogsSurface` `{logs.wait, logs.present, logs.absent}`; `SqlSurface` `{sql.query, sql.exec, sql.wait}` (path containment + denylist like files, URI with `urllib.parse.quote(path, safe="/")` so `?`, `#`, `%` are escaped, `mode=rw` / `mode=ro`, bound params only); `GuiSurface` caps `{}` (accepts the §9 shapes, never executes) | AC-7, AC-8 |
| S12 | steps | dispatch through the envelope; **capability check** (A-3): each step kind declares `needed` (e.g. `kill` → `{kill}` on the source, `network` → `{network}`, a GUI step → `{gui.<do>}`, `judge` → `{judgement}`), `missing = needed - available`; non-empty → `unverified: capability missing: <cap>` (`judge` → `unverified: judgement`, `native` → `unverified: no driver` keep their requirement wording); killed component → fail; `Undefined` → error; `UnverifiedDep` → unverified; `capture` with `"secret": true` registers the captured value with the redactor before the step log is written (S-5) | AC-8 |
| S13 | timeline | `ScenarioRun`: vars, role vars, `run.id`/`attempt`/`uid`; setup → steps; not-reached; `parallel` threads with lane overlays and join; cancel checks; deferred `absent`; step log writer | AC-6, AC-9 |
| S14 | invariants | 5xx rule; `LogWatch` per component; **wait only when new log bytes appeared since the step began** (perf note: compare the log size at step start and end; no growth → no wait, no read), then until the log is quiet (20 ms polls, unchanged and ending with a newline; `settle` is the upper bound; bytes after the quiet point belong to the next step); kill/restart ignore window; join attribution; seed/reset → error; switches | AC-17 |
| S15 | verdicts & retry | `scenario_verdict`, `combine_retry`, `run_exit`, `FlakyLedger` | AC-9, AC-10 |
| S16 | evidence | `Evidence(run_dir)` (A-8): `step_dir(step)` (creates `<attempt>/steps/<safe_name>/`), `write(step, name, obj)` (redacted JSON), `adopt(path, kind)` (moves a file a surface produced into the step dir; `kind` `text` → redacted on adoption, `binary` → kept as is), `snapshot_logs(window)`, `drop_passed`, `enforce_cap(cap)`: text files truncated largest first (kept head + marker, re-redaction not needed since already redacted), binary files deleted whole, each listed in `manifest.evidence.truncated` / `deleted`; `prune(runs_dir, keep)` | AC-12 |
| S17 | outputs | `write_result`, `write_report`, `copy_out`, `print_summary` | AC-14 |
| S18 | interruption | first SIGINT/SIGTERM sets cancel; later ones recorded and ignored; teardown in `finally` | AC-9 |
| S19 | commands | `cmd_validate`, `cmd_up`, `cmd_status`, `cmd_down`, `cmd_run`, `main(argv)`; `main` wraps everything in `except BaseException` (excluding `SystemExit`) that prints only a **redacted** traceback to stderr and exits 2 (S-5) | AC-1, AC-2, AC-4, AC-5 |

### 4.1 Substitution rules (S4)

- `$${` emits a literal `${`; `${` … `}` without nesting; unterminated `${` → validate error.
- A string equal to one placeholder returns the value with its JSON type; otherwise values are
  `str()`-ed (JSON for dict/list) and concatenated; never rescanned.
- Template scope: `env:`, `port:`, `url:` (`http://127.0.0.1:<port>` or the external URL), `dir:`,
  `instance.id`; `var:` only in external urls. Step scope adds `var:`, `<name>`, `actor`, `actor.<v>`,
  `role.<r>.<v>`, `run.id`, `attempt`, `uid`, and the template namespaces.
- Every `${env:}` value and every `{"secret"}` is registered with the redactor before use; so is every
  `capture` with `"secret": true`.
- Shell form (S-1): `shell_cmd("grep -c ${text} ${dir:backend}/x")` → command
  `grep -c "$V1RUS_ARG_1" "$V1RUS_ARG_2"/x` and env `{V1RUS_ARG_1: ..., V1RUS_ARG_2: ...}`. Inside a
  double-quoted region the reference is emitted without extra quotes (`"$V1RUS_ARG_1"` inside `"..."`
  becomes `$V1RUS_ARG_1`), so both contexts expand to exactly one literal value.

### 4.2 Scenario execution (S12, S13)

- Order: (optional reset) → `setup` → `steps` → deferred `absent` → final log invariant pass →
  evidence snapshot. A `setup` fail is `fail` with phase `setup`.
- Step names: `setup.<n>`, `step.<n>`, include children `<parent>/<fragment-id>.<n>`, lanes
  `<parallel step>.<lane>.<n>`; `name` replaces `<n>`. File names use `safe_name` (`/` → `__`).
- Address: `actor` → role → component; in an include the default actor is `as`; a lane named after a
  role uses it as the default actor.
- Across scenarios: reset after each scenario except the last; fail → reset + attempt 2; error not
  retried; reset failure ends the run with the rest `not reached` and `testbed_error`.

### 4.3 Verdict engine (S15)

- Scenario: fail > error > unverified > pass.
- Retry: attempt 2 `pass`/`unverified` → that verdict + `flaky`; `fail` → fail; `error` → fail "retry errored".
- Exit: 1 if any scenario failed (even when interrupted or the testbed broke); else 2 (error,
  `testbed_error`, interrupted); else 3 (unverified); else 0. 4 before anything runs.

## 5. CLI and outputs

```
v1rus-testbed validate <name> [--path DIR] [--project DIR]
v1rus-testbed up <name> [--path DIR] [--label L] [--var K=V]... [--project DIR]
v1rus-testbed status [<instance>] [--project DIR]
v1rus-testbed down (<instance> | --label L | --all | --orphans) [--project DIR]
v1rus-testbed run <name> [--path DIR] [--scenario ID]... [--tags T]... [--instance ID] [--var K=V]...
                  [--label L] [--keep] [--out DIR] [--keep-runs N] [--project DIR]
```

| Command | Output | Exit |
|---|---|---|
| validate | `OK` (+ `warning:` lines) / one `file: path: message` line per problem | 0 / 4 (incl. "written for a newer runner") |
| up | the instance id only (warnings on stderr) | 0; 4 invalid; 2 start/ready/seed failure, missing secret, Windows |
| status | per instance: id, testbed, label, kept, age, "newer runner" mark; per component: source, pid or container, alive, ports | 0; 4 unknown id |
| down | one line per removed instance | 0; 4 unknown id/label; 2 locked (names holder), newer runner, Windows |
| run | verdict line + `result.json` path + `report.md` path | 0/1/2/3/4 per AC-9 |

- Selection: `--scenario` ids (unknown → 4), then `--tags` filter (any tag); empty → 4; file-path order.
- `up` and `run` first reap orphans silently (locked and newer-schema instances skipped).
- `run --instance` of another testbed → 4; locked → 2 naming the holder; newer runner → 2.
- All printing goes through `Out` (redacted). `--out DIR` receives copies of `result.json` and `report.md`.

## 6. Wiring & packaging

- `plugins/v1rus-core/.claude-plugin/plugin.json`: `6.6.0` → `6.7.0` (minor: new script + one additive
  guard pattern), in the single `feat` commit (§1 Commits). Check `main` for a meanwhile bump first.
- `plugins/v1rus-core/hooks/secrets-guard.py`: one `BLOCKED_PATHS` entry (§2). Not `path-rules.py`, so no
  copy to other plugins.
- `plugins/v1rus-core/README.md`: one row for `scripts/v1rus-testbed` (slice 1: validate/up/status/down/run,
  sources, surfaces, verdicts, evidence under `.claude/testbeds/runs/`, trust model in one sentence:
  templates and scenarios are code); secrets-guard row mentions testbed instance files.
- `docs/CONVENTIONS.md`: layout line `scripts/v1rus-testbed  v1rus-core only: the testbed runner (stdlib Python)`.
- Script executable (100755), shebang `#!/usr/bin/env python3`.
- Demo layout (`tests/testbed_demo/`):

```
service/chat.py                 ThreadingHTTPServer bound to 127.0.0.1 (--host default 127.0.0.1) + sqlite3;
                                args --port --db [--host] [--refuse-restart-flag PATH]; SIGTERM exits at once
                                GET /health · POST /users · POST /login -> {token} · GET /me
                                POST /messages (Bearer) -> 201 {id} · GET /messages (Bearer)
                                DELETE /messages/<id> -> 204 but does NOT delete (the product bug)
                                GET /boom -> 500 + "Traceback ..." on stderr · GET /warn -> 200 + "FATAL ..." on stderr
                                GET /echo-secret -> body, a Set-Cookie header and the log contain $CHAT_SECRET
                                GET /bytes?n=N -> N bytes · GET /flappy -> 500 for the first 2 calls, then 200
                                --refuse-restart-flag PATH: exits 1 at start when PATH exists (reset-failure test)
compose/compose.yml             service `chat` from image python:3-alpine, service dir mounted read-only,
                                ports "127.0.0.1:${CHAT_PORT}:8000", chat.py with --host 0.0.0.0 inside the
                                container only, healthcheck on /health
testbeds/chat/testbed.json      component `backend` (process; cmd python3 chat.py --port ${port:backend.api}
                                --db ${dir:backend}/chat.db; env CHAT_SECRET {"secret": "CHAT_SECRET"}),
                                surfaces api(http)/logs/db(sql)/fs(files)/sh(cli, cwd scratch), ready http /health
                                timeout 5s, invariants.settle 20ms; roles alice, bob (vars name/password, seed POST /users)
testbeds/chat/scenarios/common/login.json        POST /login as ${actor}, capture token {"from": "json:token", "secret": true}
testbeds/chat/scenarios/pass/two-actors.json     alice sends, bob waits, sql expect count 1, checkpoint   (pass)
testbeds/chat/scenarios/pass/parallel-send.json  lanes alice/bob send, lane-local captures, sql count 2   (pass)
testbeds/chat/scenarios/pass/include-two-roles.json  include login for alice and bob, GET /me per role   (pass)
testbeds/chat/scenarios/pass/kill-restart.json   kill backend, restart, GET /health                        (pass)
testbeds/chat/scenarios/neg/product-failure.json DELETE then expect message gone                           (fail)
testbeds/chat/scenarios/neg/killed-call.json     kill backend then GET -> "component killed by this scenario" (fail)
testbeds/chat/scenarios/neg/flaky-once.json      cli counter in project scratch/: 1st fails, 2nd passes   (flaky)
testbeds/chat/scenarios/neg/unverified.json      judge + native(capture x) + step using ${x}               (unverified)
testbeds/chat/scenarios/neg/capability.json      network + clock + a web-gui step in §9 shape              (unverified)
testbeds/chat/scenarios/neg/invariant-5xx.json   GET /boom without status expectation                      (fail)
testbeds/chat/scenarios/neg/invariant-5xx-expected.json  GET /boom expecting 500                            (pass)
testbeds/chat/scenarios/neg/invariant-log.json   GET /warn                                                  (pass + suspect)
testbeds/chat-external/testbed.json + scenarios/smoke.json   external `api` urls ${env:CHAT_URL}; kill on it -> unverified
testbeds/chat-never-ready/testbed.json           same service, ready http /never, timeout 1s
testbeds/chat-compose/testbed.json + scenarios/smoke.json    compose source over ../../../compose/compose.yml (opt-in)
README.md                       what the demo is, how tests use it, the trust note
```

Scenarios tagged `demo-pass` / `demo-neg`. Process `cwd` is `../../../service`.

## 7. File-by-file work list (implementation order; one `feat` commit at the end, §1)

| # | Part | Action | Path | What | ACs |
|---|---|---|---|---|---|
| P1 | Skeleton, validate, substitution, redaction | create | `plugins/v1rus-core/scripts/v1rus-testbed` | S1–S5, S19 `validate` + argparse for all commands (others exit 2 "not implemented" until their part); `Surface`/`Source` interfaces with static `capabilities`/`actions` tables (validate needs them) | AC-1, AC-6 (static), AC-7 (shell/sql/files validate rules), AC-13 (redactor), AC-16 |
| P1 | | create | `tests/testbed_demo/service/chat.py`, `tests/testbed_demo/testbeds/chat/**`, `tests/testbed_demo/README.md` | demo | AC-15 |
| P1 | | create | `tests/test_testbed.py` | helpers + validate, substitution, shell, redactor, 3.9 tests | per test plan |
| P2 | Instances, platform, ports, process/external sources, readiness, up/status/down | modify | `v1rus-testbed` | S6–S10 (compose stage start "not implemented" until P6), `write_private`, 0700 dirs, marker env, schema guard, orphans, locks | AC-2, AC-3 (process/external), AC-4, AC-13 |
| P2 | | create | `tests/testbed_demo/testbeds/chat-never-ready/testbed.json`, `chat-external/**` | | AC-15 |
| P3 | Sequential run: surfaces, steps, verdicts, evidence, outputs | modify | `v1rus-testbed` | S11 (http, cli incl. shell env form, files with O_NOFOLLOW, logs, sql), S12 capability check, S13 sequential, S15 verdicts, S16 (`step_dir`, `adopt`, drop passed), S17, `cmd_run` without reset/retry, redacted top-level traceback | AC-5, AC-7, AC-8 (unverified kinds), AC-9, AC-12, AC-14 |
| P4 | Includes, parallel lanes, kill/restart | modify | `v1rus-testbed` | include expansion with realpath check, role captures, lanes, kill/restart, killed state | AC-6, AC-8 |
| P5 | Reset, retry, flaky, invariants | modify | `v1rus-testbed` | `reset` (with `surface.reset()`), retry loop, `FlakyLedger`, S14 with growth-only quiet wait | AC-10, AC-11, AC-17 |
| P6 | Interruption, pruning, evidence cap, compose | modify | `v1rus-testbed` | S18, `prune`, `enforce_cap` (text truncate / binary delete), `ComposeSource` (`--env-file`, published-port warning, single file rule) | AC-3, AC-9, AC-12 |
| P6 | | create | `tests/testbed_demo/compose/compose.yml`, `tests/testbed_demo/testbeds/chat-compose/**` | opt-in compose demo | AC-15 |
| P7 | Guard pattern, packaging | modify | `plugins/v1rus-core/hooks/secrets-guard.py` | one `BLOCKED_PATHS` entry | AC-16, AC-13 |
| P7 | | modify | `tests/test_git_guard.py` | `SecretsGuardTest` for the new pattern | AC-16 |
| P7 | | modify | `plugins/v1rus-core/.claude-plugin/plugin.json`, `plugins/v1rus-core/README.md`, `docs/CONVENTIONS.md` | 6.7.0, README row, layout line | AC-16 |

After each part: `python3 -m unittest tests.test_testbed` (+ `tests.test_git_guard` in P7),
`python3 scripts/check-plugins.py --all`, `claude plugin validate plugins/v1rus-core --strict`. No commit
between parts. Convention skills for the implementer: `v1rus-core:v1rus-code-policies` (inline comments
on A5, the redaction order, the shell-argument scheme), `v1rus-core:v1rus-workflow` (critical band).
`v1rus-core:v1rus-logging` does not govern this CLI's stdout/stderr (the product interface), but its
no-TEMP-LOG rule applies.

### AC coverage map

| AC | Parts / sections |
|---|---|
| AC-1 | P1 · S5, S19 validate; schema guard (A-5) |
| AC-2 | P2 · S7 ports, S10 up order/seeds, conflict retry |
| AC-3 | P2/P6 · S8 sources (env file, published-port warning), S9 readiness, S10 failure handling, S6 `spawn` |
| AC-4 | P2 · S6 identity + marker, S7 registry/orphans/locks/schema guard, S19 status/down |
| AC-5 | P3/P5 · S19 run, selection, temp instance, `--keep`, `runs` counter |
| AC-6 | P1/P4 · S4, S5 expand, S13 lanes |
| AC-7 | P1/P3 · S4 shell env form, S11 surfaces (files/sql containment, denylist, O_NOFOLLOW, URI escaping) |
| AC-8 | P3/P4 · S12 capability check, S8 kill/restart, GUI shapes |
| AC-9 | P3/P6 · S13, S15, S18 |
| AC-10 | P5 · S15, S17 |
| AC-11 | P5 · S10 reset (+ `surface.reset()`) |
| AC-12 | P3/P6 · S16 (`step_dir`, `adopt`, cap policy, prune), manifest `surfaces` |
| AC-13 | P1/P2/P3/P7 · S3, S6 env/`spawn`, `write_private`, secret captures, header masking, secrets-guard pattern |
| AC-14 | P3 · S17 |
| AC-15 | P1/P2/P6 · `tests/testbed_demo/` |
| AC-16 | P1/P7 · single file, platform, guard pattern, bump, README |
| AC-17 | P5 · S14 |

## 8. Risks / open questions; expert-reviewer lenses

1. **Size of one file** (~3200–4000 lines). Mitigation: banner sections, pure functions for
   validate/substitution/verdicts, interfaces (`Source`, `Surface`) with static capability tables.
2. **Port TOCTOU**: registry + one-shot conflict retry; a third party grabbing the port twice → exit 2.
3. **Thread + signal interplay**: every blocking call bounded so cancel is seen within ~100 ms.
4. **Redaction completeness**: single writer paths (`Evidence`, `Out`, `write_json` for outputs);
   redact-before-truncate; raw instance logs intentionally unredacted but blocked for agent file tools
   (S-8). A test scans every file under `runs/` and all stdout/stderr.
5. **Shell argument scheme**: the single-quote scanner is a heuristic over POSIX `sh` quoting
   (backslash escapes, `$'...'` treated as single-quoted); unusual constructs (here-docs) are rejected by
   validate rather than guessed.
6. **Marker check on macOS** relies on `ps eww` showing the environment of own processes; if it is not
   visible (SIP-protected binaries), the group is not signalled — safe failure, may leave a process;
   `status` shows it alive.
7. **macOS start time** resolution 1 s.
8. **Compose variability** (`ps --format json` / `config --format json` shapes): parse both array and
   JSON lines; opt-in test only.
9. **Denylist drift**: the runner's copy of secrets-guard patterns can drift; a test asserts the guard's
   `BLOCKED_PATHS` ⊆ runner's `SECRET_PATH_PATTERNS`.
10. **Mirror CI on Python 3.9**: no `process_group=`, `zip(strict=)`, `match`, `datetime.UTC`,
    `sqlite3 autocommit=`; `os.O_NOFOLLOW` exists on Linux/macOS since long before 3.9.
11. Open for the gate: A1, A4, A8, A14.

Expert-reviewer lenses for the implementation review: **security** (re-check S-1..S-10 as implemented),
**architecture** (interfaces ready for slice-2 drivers, CLI/exit-code contract, schema evolution),
**performance** (suite runtime, settle, polling, evidence cap).

## 9. Complexity assessment

Score: 9
Rationale: one new ~3.5–4k-line CLI spanning validation, a substitution language with a shell-safe argument scheme, process/compose lifecycle with pid-reuse- and marker-checked kills, cross-process locks and a port registry, threaded lanes with signal-driven cancellation, secret redaction and a guard change, a verdict/retry/flaky engine and evidence retention — concurrency, a new public CLI contract and security-sensitive containment keep it in the critical band; the reviews added scope but no new layer, so the score stays 9.

<!-- CHECKPOINT: architecture DONE @ 2026-12-11 -->
<!-- CHECKPOINT: plan DONE @ 2026-12-11 -->
