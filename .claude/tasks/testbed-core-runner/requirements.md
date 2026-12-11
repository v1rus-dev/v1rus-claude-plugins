# Requirements — testbed slice 1: core runner and backend surfaces

ASSUMPTION: Slice 1 narrows design §8: `reset` is set per component (`restart` | `none`), not as a top-level map; `reseed`/`snapshot` are rejected by validate as "not supported by this runner version" — slice 1 has no snapshots and a reset re-seeds — revisit when snapshots arrive.
ASSUMPTION: Seeds are lists of ordinary steps: a component `seed` runs after the component is ready, a role `seed` runs as that role after its component is seeded — one step language, no separate seed format — a seed-file format can be added later.
ASSUMPTION: A role is an identity over a shared component (`component`, `vars`, `seed`); no process per role; the acting role's variables are `${actor.<var>}`, any role's `${role.<name>.<var>}` — enough for backend roles; GUI roles get per-role driver instances later.
ASSUMPTION: Retry outcome rules: retry `pass`/`unverified` → that verdict with `flaky`; retry `fail` → `fail`; retry `error` → `fail` with the reason "retry errored" (the product already failed once) — `${run.id}` stays per run, `${attempt}` (1, 2) and `${uid}` (unique per attempt) avoid data collisions.
ASSUMPTION: Secret values shorter than 4 characters are not redacted (they would corrupt every artefact); the manifest records a warning naming the variable — real secrets are longer.
ASSUMPTION: Raw component logs inside a live instance's runtime directory are not redacted (the process's own output, git-ignored, deleted on `down`); every excerpt copied into evidence and every line the runner prints is — redacting a live stream would need a log proxy.
ASSUMPTION: Python 3.9 compatibility is checked by `ast.parse(..., feature_version=(3, 9))` (best effort for syntax) plus a test that greps for a list of 3.10+ stdlib APIs; no python3.9 binary is available locally — the mirror CI is the real 3.9 run.
ASSUMPTION: Tests that need Docker (the `compose` source) are opt-in (`V1RUS_TESTBED_DOCKER_TESTS=1`) and skipped otherwise, like device tests elsewhere — the default suite stays fast and offline; Docker 29 / Compose v5 are available on this machine for the opt-in run.
DECISION: Direction after the red-team and critic passes (developer's choice): keep the own manifest and scenario format; add the `compose` source to this slice so it works on real projects; an agent spike on a real project follows right after this slice, before the driver protocol. Alternatives rejected: Robot Framework (pip dependency, no `unverified`), adapters to Hurl/Playwright/Maestro as primary executors (tool dependence).
DECISION: The CLI is a new public contract (`validate`, `up`, `status`, `down`, `run`, flags, exit codes); no callers yet — later changes follow the major/minor rule in CLAUDE.md.
DECISION: No new dependencies — standard library only (`http.client`, `sqlite3`, `subprocess`, `json`, `threading`); Docker and Compose are external tools used only by the `compose` source — matches v1rus-mission.

Source of truth for the design: `docs/design/system-testing.md`, sections 3–4 (model), 8 (template),
9 (scenarios), 10 (evidence and verdict), 15 (slice 1), 16 (footprint), 17 (autonomy). This file
narrows it to slice 1, fixes what the design left open, and folds in the gap-check, red-team and
critic findings.

## Goal

A deterministic runner, `plugins/v1rus-core/scripts/v1rus-testbed`, that brings up an isolated
instance of a testbed from `testbed.json`, runs JSON scenarios against it through backend surfaces
(`http`, `cli`, `files`, `logs`, `sql`), and produces verdicts, evidence, `result.json` and
`report.md` — without an LLM, Python standard library only, Python 3.9 compatible, usable on real
projects through the `compose` source.

## Acceptance criteria

- **AC-1** — `validate` checks a template (schema version, component/source/surface types, references
  in `links`/`roles`/placeholders, unknown keys, link cycles, external URLs given only through
  `${env:NAME}` or `${var:NAME}`, never a literal host) and every scenario (step shapes, actors /
  components / surfaces exist, includes resolve without cycles, `covers` format, capture-name
  conflicts between `parallel` lanes). Exit 0 and `OK` when valid; exit 4 with one line per problem
  (`file: path: message`) otherwise.
- **AC-2** — `up` starts components in an order derived from `links` (ties broken by name), resolves
  `${port:c.s}` / `${url:c.s}` / `${dir:c}` / `${instance.id}` with values allocated for this instance,
  injects `env`, waits for readiness, runs the component seed, then the seeds of the roles on that
  component, and prints the instance id. Ports are allocated under a project-wide lock from a registry
  of ports held by live instances, bound on `127.0.0.1`; if a component dies during readiness with a
  port conflict, `up` retries that component once with new ports. Two instances of the same template
  run side by side without collisions. URLs always use `127.0.0.1`, never `localhost`.
- **AC-3** — Sources: `process` (command in its own session / process group, stdout and stderr to the
  component log outside its data directory, `PYTHONUNBUFFERED=1` set), `compose` (`docker compose -p
  <instance-id> -f <file> up -d <services>`, readiness from the compose healthcheck or the component's
  own `ready`, ports from the template's placeholders passed as environment variables to compose,
  `down -v` on teardown), and `external` (an already running service; no lifecycle). Readiness checks:
  `http` (2xx), `tcp`, `log` (regex appearing after the start offset), `sql`, `cmd` (exit 0), `compose`
  (healthy); each with a timeout, and readiness fails fast if the process exits. A failure aborts `up`
  with exit 2, names component and stage (start / ready / seed), shows the redacted log tail, and
  stops what was already started.
- **AC-4** — `status [<instance>]` lists this project's instances (id, testbed, label, kept, age,
  components with pid / container and alive flag, ports). `down <instance> | --label L | --all`
  stops and removes. `down --orphans` (also run at the start of `up` and `run`) removes instances that
  are not kept and whose owning runner is gone. Every kill checks the recorded (pid, process start
  time) of each process group first and never signals a group whose leader does not match. `up`,
  `run`, `down` and the reaper take a per-instance lock; a locked instance is skipped by the reaper and
  refused by another `run`/`down` with exit 2 naming the holder.
- **AC-5** — `run <name> [--scenario ID]... [--tags T]... [--instance ID] [--var K=V]... [--label L]
  [--keep] [--out DIR]` validates first (invalid → exit 4), selects scenarios (empty selection or an
  unknown id → exit 4), brings up a temporary instance unless `--instance` is given, resets between
  scenarios (AC-11), tears the temporary instance down at the end (`--keep` leaves it up and kept).
- **AC-6** — Variables and timeline. One timeline: steps in order; `parallel` lanes run concurrently
  and join before the next step. `setup` runs before `steps`. `include` inserts a fragment; inside it
  `${actor}` is the role given by `as` and `capture` writes to that role's variables (`${actor.token}`),
  so including the same fragment for two roles never collides; nested includes allowed, cycles are a
  validate error. Substitution is single-pass (captured and `--var` values are never re-expanded);
  `$${` escapes a literal `${`; a string that is exactly one placeholder keeps the value's JSON type.
  Captures inside a `parallel` lane are lane-local and merged at the join. Template fields may use
  only `${env:}`, `${port:}`, `${url:}`, `${dir:}`, `${instance.id}`; scenario fields add `${var:}`,
  `${name}`, `${actor.x}`, `${role.r.x}`, `${run.id}`, `${attempt}`, `${uid}`.
- **AC-7** — Surface steps:
  - `http` (stdlib `http.client`, no proxy): method, path, query, headers, JSON or text body;
    `expect` status / JSON path equals, contains, exists / body contains; `capture`; `wait` polls
    until the expectation holds (responses while polling are not checked for invariants). Request
    and response bodies in evidence capped at 64 KB each.
  - `cli`: argv or a string split with `shlex` **before** substitution, each argument substituted
    separately; `"shell": true` runs through a shell and never splices values into the command
    string: each placeholder becomes `"$V1RUS_ARG_<n>"` and its value is passed in the child's
    environment (a placeholder inside single quotes is a validate error). Runs in its own session; on
    timeout the whole group is killed. `expect` exit code, stdout / stderr contains / regex; `capture`
    stdout.
  - `files`: write (parents created, UTF-8 text), read, exists / not exists, contains / equals; paths
    are relative, resolved with `realpath` and rejected if they leave the surface root (also through
    symlinks; opened with `O_NOFOLLOW` and checked with `fstat`); paths matching the secret-file
    patterns of `secrets-guard.py` or lying under `.claude/testbeds/.instances/` are rejected; a root
    outside the instance and project directories is a validate error.
  - `logs`: `wait` for a regex after the scenario's start offset; `expect present`; `expect absent`
    evaluated at the end of the scenario window.
  - `sql` (SQLite), in the design's form: `{"surface": "sql", "expect": {"query": "...", "params":
    {...}, "equals" | "count" | "rows": ...}}` and `{"surface": "sql", "exec": {"sql": "...", "params":
    {...}}}`; `path` contained in the instance or project directory (realpath) and not matching the
    secret-file patterns; opened with a URI (`?`, `#`, `%` escaped; `mode=rw` for `exec`, `mode=ro`
    for `expect`/`wait`), so a missing file is an `error`, never silently created; one connection per
    step with the step timeout as busy timeout; values passed only as bound parameters (`params`),
    never substituted into the SQL text.
- **AC-8** — Condition steps: `kill` (SIGTERM, 5 s grace, then SIGKILL; `signal` overridable) and
  `restart` (stop, start, ready — no wipe, no seed) on `process` and `compose` components. After a
  `kill` the component is in state `killed` until a `restart`; a step addressed to a killed component
  is `fail` with the reason "component killed by this scenario". `network`, `clock`, `background`,
  steps on GUI surface types, and `kill`/`restart` on an `external` component are `unverified:
  capability missing: <what>`. `judge` → `unverified: judgement`; `native` → `unverified: no driver`.
  A step that needs a variable captured by an `unverified` step is `unverified` too, not `error`.
- **AC-9** — Verdicts: step `pass | fail | unverified | error`; after `fail` or `error` the scenario's
  remaining steps are `not reached`. Scenario: any fail → fail; else any error → error; else any
  unverified → unverified; else pass. Run exit code by priority: **1** if any scenario failed (even if
  the run was later interrupted or the testbed broke — a product failure is never hidden); else **2**
  if anything errored, the testbed could not be (re)started, or the run was interrupted; else **3** if
  anything is unverified; else **0**. **4**: invalid template, scenario or arguments (usage), empty
  selection, unknown id — nothing ran.
- **AC-10** — A failed scenario is re-run once after a reset (retry rules in the assumptions); an
  errored one is not. Flaky marks are appended atomically under a lock to
  `.claude/testbeds/runs/flaky.json` (scenario id, testbed, run id, date, first failure's reason);
  it lives with the evidence and is never committed. `report.md` lists flaky scenarios and how many
  earlier runs marked them.
- **AC-11** — Reset (between scenarios, before a retry): per component `restart` or `none` (default
  `restart` for `process` and `compose`, `none` for `external`). Order: snapshot the log excerpts of
  the scenario first; stop components in reverse `links` order; wipe each restarted component's data
  directory (compose: `down -v` then `up`); start in `links` order; ready; component seed; seeds of
  the roles on that component. Dependents of a restarted component are restarted too.
- **AC-12** — Evidence in `.claude/testbeds/runs/<run-id>/` (run id `YYYYMMDD-HHMMSS-<6 hex>`):
  `manifest.json` (template and content hash, instance id, label, variables redacted, components with
  source and ports, timings, runner version, secret warnings), per scenario and attempt
  (`<scenario>/attempt-<n>/`) a step log (verdict, duration, action as executed, reason; lane steps
  named `<step>.<lane>.<n>`), HTTP / SQL / CLI evidence per step, component log excerpts (64 KB tail
  each) for the scenario window. Passed attempts keep only the step log. Total evidence per run capped
  (default 50 MB; over the cap the largest bodies are truncated, noted in the manifest). Runs beyond the
  count cap (default 20, `--keep-runs N` or `V1RUS_TESTBED_KEEP_RUNS`) are pruned oldest first; a run
  in progress holds an `flock` and is never pruned; a stale lock (no holder) does not protect. The
  runs and instances directories carry their own `.gitignore` (`*`).
- **AC-13** — Secrets: `{"secret": "NAME"}` in `env` or `vars` is read from the runner's environment;
  a missing secret fails `up`/`run` with exit 2 naming the variable. `up` stores the resolved secret
  values in the instance directory (mode 0600) so a later `run --instance` redacts them too. Redaction
  covers every value from `secret`, every value read through `${env:}`, and their base64, URL-encoded
  and JSON-escaped forms, longest first, in every file the runner writes and everything it prints
  (stdout, stderr, error messages). Component processes get a minimal base environment (`PATH`,
  `HOME`, `LANG`, `LC_ALL`, `TMPDIR`, `TZ`, `USER`, `SHELL`, `PYTHONUNBUFFERED`) plus what the template
  declares — never the runner's whole environment.
- **AC-14** — Outputs: `result.json` (run id, verdict, exit code, per scenario verdict, flaky flag,
  attempts, per step verdict and reason, evidence paths; also written when `up` fails, with the
  component and stage) and `report.md` (verdict, counts, unverified with reasons, failures with the
  failing step, expected vs actual and evidence paths, invariant suspicions, flaky list, testbed
  errors with component and stage). Written to the run folder and, with `--out DIR`, copied there.
  stdout: the verdict line and the two paths only.
- **AC-15** — Demo in `tests/testbed_demo/`: a chat service on `http.server` + `sqlite3` started with
  `sys.executable`, a template with the service as a `process` component and two roles (`alice`,
  `bob`), and scenarios covering a passing two-actor flow, a product failure, a parallel block, a
  flaky scenario (counter file outside the data directory), an unverified step, a missing capability,
  an `external` component (URL from `${env:}`), `kill`/`restart`, include for two roles, invariant
  hits, and a separate template whose readiness never passes (short timeout). An opt-in compose demo
  with the same service. Tests copy the demo into a temporary project and never write to this
  repository's `.claude/`; default run is offline (localhost only) and without Docker.
- **AC-16** — Single executable script, standard library only; Python 3.9 checked as in the
  assumptions; Linux and macOS (process start time via `/proc` on Linux and `ps -o lstart=` on macOS).
  On Windows `up` and `run` exit 2 with "not supported on Windows yet"; `validate` works. `v1rus-core`
  gets a minor bump; README gets one entry. No new agent, skill, command or hook; `secrets-guard.py`
  closes the instance directory (everything under `.instances/<id>/` but `data/`) to file tools,
  Grep/Glob paths and Bash reads, matching normalised paths, in the same minor bump; nothing in the
  always-on context changes.
- **AC-17** — Invariants checked by code without an expectation in the scenario: an HTTP 5xx response
  to a step (unless the step expects that status, and not while a `wait` is polling) **fails** that
  step with `invariant: 5xx`. New log lines matching a component's error pattern
  (`invariants.log_errors`, case-sensitive, default `Traceback|FATAL|panic:`) are checked after each
  step once the log is quiet (polled every 20 ms: unchanged and ending with a full line; `settle`,
  default 200 ms, is the upper bound) and reported as **suspect** (in `report.md` and
  `result.json`, not failing) unless the component sets `invariants.log_errors_fail: true`. Lines in
  the window of a `kill`/`restart` are ignored; in a `parallel` block a hit is attributed to the join;
  during seed or reset a 5xx or a fail-mode log hit is an `error`. Invariants can be switched off per
  component or per step.

## Resolved details

**Locations.** `--project DIR` (default: current directory). `<name>` →
`<project>/.claude/testbeds/<name>/testbed.json`; `--path DIR` for a template folder elsewhere.
Scenarios `<template>/scenarios/**/*.json`; fragments in `scenarios/common/` are not run. Instances
`<project>/.claude/testbeds/.instances/<id>/` (component data dirs `data/<component>/`, logs
`logs/<component>.log`, `secrets.json` 0600, `instance.json`, lock); evidence
`<project>/.claude/testbeds/runs/`.

**Source schemas.**
- `{"process": {"cmd": [argv...] | "string", "cwd": "<relative to the template dir>"}}`; component
  `env` applies; no shell.
- `{"compose": {"file": "<relative path>", "services": ["..."], "env": {...}}}`; one compose project per
  instance (`-p <instance-id>`); the template's `env`/placeholders are exported to compose so the
  compose file can map `${...}` ports.
- `{"external": {"urls": {"<surface>": "${env:NAME}"}}}`.
- Other source keys (`build`, `image`, …) pass validate with a note and fail `up` with exit 2,
  stage `start`, "source not supported by this runner version".

**Surfaces.** `http`, `cli` (`cwd` default `${dir:c}`), `files` (`root` default `${dir:c}`), `logs`,
`sql` (`path`). GUI types pass validate; their steps are unverified.

**fail vs error.**

| Situation | Verdict |
|---|---|
| expectation not met (status incl. 4xx/5xx when expected otherwise, JSON, stdout, exit code, file, rows, log) | fail |
| `wait` timed out | fail |
| a `setup` step fails its expectation | fail (phase `setup`) |
| step to a component this scenario killed | fail |
| connection refused / reset to a component that should be up | error |
| `cli` command not found / not executable | error |
| a component died unexpectedly | error |
| SQLite file missing or locked beyond the step timeout | error |
| undefined variable at run time | error (unverified if it comes from an unverified step) |
| interruption | error (`interrupted`) |

**Flow across scenarios.** A failed or errored scenario ends only itself; the instance is reset and
the next one runs; dead components come back with the reset. Only when the reset fails are the rest
`not reached`. No prompt, no human input.

**Flow inside a scenario.** After fail/error the scenario stops (rest `not reached`); `unverified`
does not stop it. `parallel`: lanes run to the join, each lane stops at its own first fail/error;
after the join the scenario stops if any lane failed. Interruption sets a cancel flag every lane checks
between steps; HTTP and CLI calls use their own timeouts. `checkpoint` is recorded in the step log.

**Durations.** `"500ms"`, `"10s"`, `"2m"` or seconds; defaults: `wait` 10 s, readiness 30 s, HTTP 10 s,
`cli` 60 s, SQL 5 s, kill grace 5 s.

**Interruption.** SIGINT/SIGTERM: current step `error: interrupted`, rest `not reached`, partial outputs
written, temporary instance torn down; teardown is idempotent and a second signal during it does not
leave processes behind. Exit code per AC-9.

**Harness interplay.** A test pipes the agent's Bash command that invokes the runner through
`secrets-guard.py` and `git-guard.py` and asserts neither blocks it (the guards see only that command;
the runner's own subprocesses are outside them).

## Affected modules

- New: `plugins/v1rus-core/scripts/v1rus-testbed`; `tests/test_testbed.py`; `tests/testbed_demo/`.
- Changed: `plugins/v1rus-core/.claude-plugin/plugin.json` (minor bump), `plugins/v1rus-core/README.md`,
  `plugins/v1rus-core/hooks/secrets-guard.py` (instance-directory patterns) and its test.
- Unchanged: every skill, agent, command, the other hooks and the charter.

## Out of scope

`v1rus-testbed act`, the CPU/RAM/disk check, driver protocol and discovery, GUI surfaces, `build` /
`image` sources, snapshots, the provisioning ladder (Docker missing → the compose source fails `up`
with an install hint), the agents, skill, command and hook, `--matrix`, integration with `/feature`,
`/bugfix`, `check` or `verifier`, the oracle snapshot, non-SQLite databases (reachable through `cli`
with the database's own client).

## Not checked

- Tracker / wiki / design: none connected for this repository — the design document is the source.

<!-- CHECKPOINT: requirements DONE @ 2026-12-11 -->
