# System testing on testbeds (design notes)

Status: discussion, nothing implemented. Started 2026-12-11.
Naming: "testbed" (chosen over "stand", "sandbox" — clashes with the Claude Code Bash sandbox — and
"test environment" — clashes with shared QA servers in projects).
Goal: let the harness run complex checks on assembled systems ("testbeds") that it builds itself, and
ideally replace 95–99% of a manual tester's work. The testbed is not tied to any platform or tool:
mobile is one kind of component among many.

## 1. Current state of testing in the harness

What exists (`v1rus-core` plus stack layers):

- `v1rus-workflow`: preparation / quality / acceptance gates; complexity bands (tests only from 7, a
  bug fix always gets a red-green regression test); pyramid L0 build → L1 static analysis → L2
  unit/integration; public-API floor; author fixes broken tests; re-run scope; baseline; routing by
  task type.
- Executors: `check` (one PASS/FAIL verdict), `verifier` (long runs), `test-writer`, `write-tests`,
  `generate-test-plan` (L2 only), `multiexpert-review` test-plan profile, `/feature` and `/bugfix`
  test loops.
- Stack layers: `*-testing` skills and pipeline profiles (Android `src/test` with `androidTest`
  opt-in, KMP `commonTest`, Flutter, .NET, Node with supertest E2E and Testcontainers, React with
  Playwright, Go and TS rules).

Gaps found:

1. `write-tests` still scopes itself to Kotlin/Swift and calls other ecosystems out of scope.
2. The core pyramid stops at L2 and `generate-test-plan` forbids E2E/UI/device cases, while the Node
   and React layers already describe E2E (supertest, Playwright).
3. No rules for flaky tests, coverage thresholds, mutation or property-based testing.
4. Running the real app is formalised only as "visual match reviewed manually"; device and GUI
   automation available through MCP is not used by the rules.
5. When a network, device or service is missing, the pipeline works around it (fakes, skipped
   tests) instead of assembling it.

## 2. Roles

| Role | Does | Viewpoint | In the harness |
|---|---|---|---|
| Developer | writes code and its unit/integration tests (L0–L2) | white box | `implementer`, `test-writer`, `verifier`, `reviewer` |
| Automation engineer | deterministic scenarios on an assembled system, regression | black box, scripted | the `v1rus-testbed` runner, called by `verifier` (new) |
| Manual tester | test strategy by risk, test design, exploration, judging right vs wrong, triage, bug reports | by risk and test type; uses black-, grey- and white-box techniques, expected values only from the oracle | `tester` agent (new) |

The new roles **add a level, they replace nothing**. `test-writer` keeps writing L2 tests from the
test plan, `implementer` keeps writing code, `verifier` keeps running the build and tests, `reviewer`
keeps reviewing the diff. The testbed adds a check of the assembled system from the outside, which no
existing role does.

The testbed is the shared ground for the two roles that test the assembled system from outside. They form a loop: the tester finds an
issue → the finding is recorded as a deterministic scenario → the scenario joins regression. The
95–99% goal is for the pair: without the automation side every run goes through an LLM (expensive,
unstable); without the tester side nothing new is ever found.

## 3. Definition of a testbed

> A **testbed** is a system of several running components that the agent assembles itself and drives
> fully automatically. In it one or more applications — including several instances of the same
> application in different roles — run together in near-real conditions; the agent acts on them and
> observes the result without a human.
>
> A testbed is defined by a **template** (description + prepared artefacts). Every task gets its own
> isolated **instance**. A template is either persistent (lives in the project) or temporary (only
> for one task).

Boundaries (agreed):

- A testbed is a system, not a test. A unit test with fakes, however large, is not a testbed. Marker:
  several separately running, connected components.
- No human inside. Every control and observation channel is automated. A part that cannot be
  automated is replaced by a simulator; if that is impossible it drops out of the testbed and is
  reported as unverified.
- The agent builds it, from the project's code and configs.
- Multiple instances of one application in different roles are a target case. Each instance has its
  own identity: account, data, device serial or container. The template names roles
  ("user A", "user B"), not just applications.
- Each task gets its own copy. "Persistent" means the template and prepared artefacts (built images,
  snapshots, seeded data dumps) survive and the next start is fast; the running instance is always
  per task, isolated by ports, names, serials and data directories, every resource labelled with the
  task id.
- Resources: the agent checks free CPU, RAM and disk before starting; if parallel copies do not fit
  it queues or serialises them, and records each such decision in the report.
- Time: only shifting the clock through the platform's normal settings (the agent does it like a
  user would). No accelerating timers, no code changes for time control.

## 4. Model: component → surface → driver

```
testbed
 └─ components (anything: mobile app, service, web app, CLI, database, agent host, firmware…)
     └─ surfaces (how the component is reached: GUI, API, CLI, files, messages, logs…)
         └─ surface driver (a concrete tool; a baseline driver always exists)
```

- **Component**: something running inside the testbed. One component may have several surfaces
  (a mobile app: GUI, logs, its local database; a service: HTTP, logs, database, queue).
- **Surface**: a channel through which the agent acts on or observes a component. Tool independence
  lives here: every surface has a standard capability set; which driver implements it does not
  matter to the testbed.

### Capability groups (common to every component)

| Group | Contents |
|---|---|
| Lifecycle | prepare, start, readiness check, reset, snapshot/restore, stop, tear down |
| Isolation | instance label; allocation of ports, directories, identities |
| State | seed data, establish preconditions |
| Act | an action through a surface: tap, HTTP request, command, file, message, clock shift |
| Observe | snapshot of visible state (screenshot, DOM, UI tree, stdout, database query), logs, traces, event stream |
| Wait | until a condition: element, log line, database record, message in a queue |
| Conditions and faults | network, clock, resources, kill/restart, latency, dependency errors |
| Links | connect components: routing, each other's addresses |
| Evidence | export everything collected in a common format |

A scenario is written in the same terms: "actor A on component X: act, wait, assert", plus sync
points between actors. Example: "admin approves the order in the web panel → the mobile app shows
the new status → the database holds status `approved`".

### Surfaces and baseline drivers

| Surface | Baseline driver (no third-party tools) | Better drivers (examples) |
|---|---|---|
| Mobile GUI | `adb` / `emulator`, `xcrun simctl` | dedicated device tools, mobile-mcp, Maestro, Appium |
| Web GUI | headless browser (via the provisioning ladder) | Playwright |
| API (HTTP, gRPC, WS) | `curl`, `grpcurl`, `websocat` | contract clients |
| CLI / TTY | shell, pty | expect-like drivers |
| Files | file system | — |
| Messages | broker client | — |
| Stores | native database client | — |
| Agent host | `claude` / `codex` CLI in non-interactive mode | — |
| Hardware / firmware | emulator (QEMU), virtual serial | — |

Model check (it must cover these without stretching):

| Example | Components | Surfaces |
|---|---|---|
| Chat, two users | 2 mobile clients (roles A, B), backend, database | GUI ×2, API, store |
| Shop | web app, backend, payment mock, database | web GUI, API, store, logs |
| CLI tool / migration | the tool, fixture directory | CLI, files |
| v1rus itself | agent host with plugins, dummy project | agent host, files, hook logs |
| Data pipeline | producer, broker, worker, store | messages, store, logs |
| Firmware | QEMU with the image, sensor simulator | serial, files |

### Tool independence

- A baseline driver always exists for every surface, built from the platform's own tools. Without
  any better driver the testbed still works — slower and leaning more on the LLM.
- Capability negotiation: a driver reports what it can do; each check declares what it needs. A
  missing capability is either built one level up (e.g. several devices as several driver instances
  coordinated by v1rus) or the check is reported as unverified with the reason. Never a silent skip.
- Scenarios and evidence use a neutral format, so switching drivers does not mean rewriting
  regression (scenario format: section 9).
- Driver choice ladder: named by the project → found on the machine → baseline driver (discovery
  protocol: section 13).
  The choice and any lost capabilities go into the report.
- No concrete tool is named in v1rus; a project names its drivers in its own `CLAUDE.md`.

### Tool provisioning ladder

The agent may install what it needs, in this order, stopping at the first step that works:

1. Already installed → use it.
2. Container → for whatever runs well in one: services, databases, browsers, CLIs.
3. Harness user-space cache (e.g. `~/.cache/v1rus/toolchains/`) → SDKs, emulator images, browser
   binaries, specific runtime versions. Official sources only, checksums verified, versions written
   to the testbed manifest.
4. System-level installs (sudo, package manager, drivers, KVM) → never by the agent. It collects them
   up front and hands the developer ready commands once, then works without stopping.

Rejected alternatives: install anything (pollutes the machine, needs sudo which `git-guard` blocks,
not reproducible); only what is installed (blocks on a fresh machine); everything in containers
(Android emulator heavy, iOS simulator impossible outside macOS, GUI/GPU hard).

## 5. What ships

Principle: whatever can be done deterministically is done by code; an agent only where judgement is
needed.

`v1rus-core`:

| Item | Kind | Purpose |
|---|---|---|
| `v1rus-testbed` | script (runner, like `v1rus-mission`), Python stdlib only | the whole lifecycle without an LLM: read the template, check resources, allocate ports/directories/labels, start components in order, readiness, reset, tear down; orphan collector; run deterministic scenarios; collect evidence; JSON result with an exit code |
| `testbed` | skill | knowledge for the agent: model, contract, reading results, oracle rules, when a testbed is needed |
| `testbed-builder` | agent | when there is no template: studies the project (compose, Dockerfiles, CI, build files) and drafts one |
| `tester` | agent | the manual-tester role: test design, exploring a live instance, checking against the oracle, triage, bug reports, turning findings into scenarios |
| `test-reviewer` | agent | independent review of the tester's work in a fresh context (section 20): oracle review, test conditions, scenarios entering regression, the second look at serious fails; returns findings, never approvals |
| `verifier` | existing agent | the automation role once pipelines integrate the testbed (section 7): calls the runner for regression, returns PASS/FAIL; unchanged until then |
| `/testbed` | command | `up` / `down` / `status` / `list` / `run` |
| SessionStart report | extension of `mission-hooks.py` | reports instances left over from earlier sessions and offers cleanup, in the same SessionStart output as missions (no new hook) |

Stack layers: baseline surface drivers as scripts (e.g. a mobile wrapper over `adb` / `simctl`
exposing `screenshot`, `tree`, `tap --id`, `wait --element`); skills on assembling that stack's
components (compose, Testcontainers, Playwright as a driver, the mobile driver ladder).

Target project: `.claude/testbeds/<name>/` — template and scenarios in git.

Later, if needed: the runner also exposed as an MCP server for one uniform act/observe toolset across
surfaces. Start with CLI + skill; actions go through the runner so they can be recorded (section 9),
a GUI driver's own MCP is used directly only to look around.

## 6. Tester behaviour

- The `tester` never fixes product code. It tests and reports. Reason: the one who checks must stay
  independent; a checker that fixes is tempted to bend the check (the charter forbids bending tests
  to pass), like `reviewer` and `verifier` today.
- Exception: its own artefacts — scenarios and the testbed template (broken selector, unstable wait,
  outdated step). Before changing a failed scenario it decides, against the oracle, whether this is a
  bug or an intended change.
- Every finding gets a severity and an "in scope of the task / not" mark.
- A standalone QA pass (no task, e.g. before a release) produces **only a report**: bugs with steps,
  video, logs and severity. What to fix is the developer's call (manual `/bugfix`, a mission, or
  tickets).

### Test design

The format, the bug report and the kinds of checks are fixed elsewhere (sections 9, 10, 12); this
is how the `tester` decides *what* to check and when an area is done. The model knows the techniques;
the point is to require them and leave artefacts a script can check, not to teach them.

- **Charter per area**: goal, boundaries (in / out), done criterion. An area is done when every
  oracle entry in it is covered by at least one scenario (`covers`) and the techniques below were
  applied, not when the budget runs out; the cost cap (section 18) only stops a runaway.
- **Techniques**: equivalence classes and boundary values for inputs; state transitions for flows;
  a role × action matrix for permissions; negative paths; empty, error and loading states;
  interruption (kill / restart, network loss) where the testbed allows it.
- **Expected values come from the oracle, never from the code.** Reading the implementation to derive
  "expected" freezes today's behaviour as correct. Code may be read to find *where* to look (changed
  paths, hidden states), not *what* the answer is.
- **Assertion strength**: a mutating step is checked by its effect (store, another role's view,
  logs), not only by a status code or a visible element. `validate` warns on a scenario whose
  checks are only statuses or visibility.
- **No weakening when repairing**: fixing an own flaky scenario (selector, wait) must not remove or
  loosen an assertion; a repair that does is a finding for the developer, not a silent edit.
- No golden example scenarios in the skill: examples pull every project towards their shape. The
  skill carries anti-examples instead (status-only check, expected derived from code, click-only
  check).

## 7. Integration with `/feature` and `/bugfix`

**Decision for the start: no integration.** The testbed lives separately (`/testbed`, standalone QA
pass with a report). Real projects first show the cost in time and tokens, the hit rate and the false
positives; thresholds are set from that data, not guessed.

Draft rules for later integration (to be validated, not adopted):

- Proportionality: not every change and not every bug deserves a testbed check.
- Split by cost: regression on the testbed is deterministic and cheap (mostly start-up time);
  exploration by the tester is an expensive LLM run.

| When | Regression | Tester |
|---|---|---|
| Complexity 1–6 | no | no |
| Complexity 7–8 | only if a template exists and the change touches its scenarios | no |
| Complexity 9–10 | yes | yes, changed area only |
| Cross-component change (client↔server, several roles), migration, from complexity 7 | yes | case by case |
| Explicit request | yes | yes |

- No template is built from scratch inside a feature except at complexity 9–10; otherwise the report
  suggests creating one.
- Inside a pipeline only blocker/critical bugs in the changed area go back to `implementer` in the
  same run; everything else (minor, cosmetic, out of scope, pre-existing) goes to the report
  unfixed — the minimal-diff rule.
- `/bugfix`: the regression is still an ordinary test; a testbed scenario only when the bug is
  system-level and cannot be reproduced at L2 (e.g. a race between two clients).

## 8. Template format (decided)

- A thin own manifest that references existing project configs (compose service, build command,
  image, binary) instead of repeating them. Compose alone cannot express devices, browsers, agent
  hosts, roles or surfaces; a fully own format would duplicate and drift.
- JSON (`testbed.json`): the runner is Python stdlib only and the mirror CI runs Python 3.9 (no
  YAML without a dependency, no `tomllib` before 3.11). No comments, so a `notes` field on any object
  plus a `README.md` next to it.
- Contents: components (type, source, surfaces, readiness, links, env), roles separate from
  components (a role = an instance of a component with its own identity and seed), state and reset,
  placeholders for ports and addresses (`${port:backend.api}`, `${url:backend.api}`) allocated per
  instance by the runner, secrets by environment variable name only. Start order is derived from
  `links`. `v1rus-testbed validate` checks schema, references and placeholders before `up`.
- Not in the template: concrete drivers (only the surface type; the driver comes from the ladder),
  scenarios (separate format).
- Location: persistent `.claude/testbeds/<name>/` (`testbed.json`, `README.md`, `seed/`,
  `scenarios/`); temporary `.claude/tasks/<slug>/testbed/`. Same format.
- Configuration matrix (device profiles, locales, OS versions) is a run parameter
  (`run --matrix …`), not part of the template: the template describes the system, the matrix is a
  choice for one run.
- No template composition at the start; add it when real duplication between templates appears.

Example:

```json
{
  "schema": 1,
  "name": "chat",
  "components": {
    "db": {
      "type": "store",
      "source": { "compose": "docker-compose.test.yml", "service": "postgres" },
      "surfaces": { "sql": { "type": "sql", "url": "${url:db.sql}" } },
      "ready": { "sql": "select 1" }
    },
    "backend": {
      "type": "service",
      "source": { "compose": "docker-compose.test.yml", "service": "api" },
      "env": { "DATABASE_URL": "${url:db.sql}", "JWT_SECRET": { "secret": "TEST_JWT_SECRET" } },
      "surfaces": { "api": { "type": "http", "port": "${port:backend.api}" }, "logs": { "type": "logs" } },
      "ready": { "http": "/health" },
      "links": ["db"]
    },
    "client": {
      "type": "app",
      "platform": "android",
      "source": { "build": "./gradlew :app:assembleDebug", "artifact": "app/build/outputs/apk/debug/*.apk" },
      "env": { "API_URL": "${url:backend.api}" },
      "surfaces": { "gui": { "type": "mobile-gui", "profile": "phone-medium" }, "logs": { "type": "logs" } },
      "links": ["backend"]
    }
  },
  "roles": {
    "alice": { "component": "client", "seed": "seed/alice.json" },
    "bob":   { "component": "client", "seed": "seed/bob.json" }
  },
  "reset": { "db": "reseed", "client": "snapshot" },
  "notes": "Two users chatting; backend and db from the test compose file."
}
```

### Where the files come from

Nobody hands the agent these files: `testbed-builder` writes them itself from the project's code and
configs, and no person is asked for them. The analogy below only explains what the files are: the
template plays the role of the wiki page a manual tester gets about a test environment ("here is the
test server, two test accounts, how to reset the database"), written so that a script can bring it up
without an LLM.

| Manual tester's world | Testbed |
|---|---|
| Test environment set up by DevOps, wiki page about it | `testbed.json`, written by `testbed-builder`, brought up by the runner |
| Test accounts and data | `seed/` |
| Test cases in a test management tool | `scenarios/` |
| Run results, bug reports | evidence and the report |
| The tester's judgement and exploration | the `tester` agent |

Rule for repairs: the builder may fix how a component starts, but it never makes a check weaker
(longer or looser readiness, a real component replaced by a mock, a surface removed) silently. Such a
change is recorded in the template's `notes` and reported, and the checks it affects are reported as
`unverified` until the developer accepts it.

External URLs in a committed template come only through `${env:NAME}` (validate rejects literal
hosts), so internal hostnames never land in git.

Lifecycle:

1. First QA pass on a project, no template → `testbed-builder` studies the project and drafts
   `testbed.json`; the runner validates it and tries `up`; the builder iterates until it comes up;
   it is committed on the task branch like any other agent output. No separate approval step: the
   developer sees it in the normal review of the branch.
2. Later runs → the runner uses it as is; no LLM tokens spent on setup.
3. The project changes (new service, new env variable) → `up` or readiness fails → the builder
   updates the template and shows the diff. A new need from testing (a third role) → added the same
   way. Hand edits are rare.

The only points where a person is involved are the ones the charter already has: system-level
installs (provisioning ladder, step 4) and secrets the agent may not acquire (it uses mocks or test
doubles instead, and reports what that leaves unverified).

Expected size: usually one template per project, sometimes two (e.g. full system and backend only).
What grows over time is `scenarios/` (regression) and `seed/`, not templates.

## 9. Scenario format (decided)

Requirements a scenario format must meet:

- Written by an agent (`tester`), executed by the runner deterministically without an LLM, so
  regression stays cheap.
- Tool independent: steps are in terms of roles, components, surfaces and capabilities, never of a
  driver.
- Multi-actor, with ordering between actors.
- Survives UI changes: targets are semantic (id, text, accessibility label), assertions are about
  meaning ("error text X is shown"), not about the widget that shows it.
- Can assert across surfaces in one scenario: GUI, API, database, logs.
- Traceable to the oracle: every scenario lists the acceptance criteria it covers.

Decisions:

- **Own neutral format.** Existing formats each cover one surface (Maestro: mobile/web GUI;
  Playwright: web) and none expresses several actors over GUI + API + database. Drivers do not get a
  converted file: the runner executes the scenario step by step and calls the bound driver for each
  step.
- **JSON**, for the same reasons as the template (stdlib parser, Python 3.9). One step per line keeps
  review diffs readable; `title` and `notes` carry the human explanation.
- **Executable steps, with an explicit judgement step.** Everything a script can check is a structured
  step. What needs judgement ("the screen matches the design frame", "the message reads naturally")
  is a `judge` step with a natural-language criterion. The regression run never guesses: it reports
  `judge` steps as `unverified: judgement` unless the run is driven by `tester`. A scenario without
  `judge` steps is fully deterministic.
- **One timeline across actors.** Steps run in order, so "Alice sends → Bob sees it" needs no sync
  primitives. Concurrency (races, simultaneous edits) is an explicit `parallel` block of per-actor
  lanes that joins before the next step.
- **Coordination lives in the runner.** The runner owns the timeline and sends each step to the
  driver instance of that role, so multi-actor scenarios need nothing special from drivers. A driver
  that runs several devices itself is just a more efficient way to host several roles.
- **Target resolution chain:** id → text → accessibility label → relative coordinates. Coordinates are
  allowed but flag the step as fragile in the report.
- **Conditions and faults are steps** (`network`, `clock`, `kill`, `restart`, `background`), each
  needing the matching capability; a missing capability makes the step `unverified`, never skipped
  silently.
- **Variables and includes:** `vars` with defaults overridable at run time, `${run.id}` for unique
  data, secrets by environment variable name only, `include` for shared fragments (login) bound to a
  role.
- **Escape hatch for existing project tests:** a `native` step runs a driver-specific test (for example
  an existing Playwright spec). It is allowed, but marks the scenario as bound to that driver.
- **Step verdicts:** `pass`, `fail`, `unverified` (missing capability or judgement), each with
  evidence.
- **Location:** `.claude/testbeds/<name>/scenarios/<area>/<id>.json`, shared fragments in
  `scenarios/common/`.

Consequence for exploration: to make findings recordable, `tester` acts through the runner
(`v1rus-testbed act <role> <surface> <action> …`), which calls the driver and logs the step; a
finding is saved as a scenario from that log. A driver's own MCP may be used directly for looking
around (observe-only); actions taken that way are not recordable.

Example:

```json
{
  "schema": 1,
  "id": "chat-send-message",
  "title": "Alice sends a message, Bob receives it",
  "covers": ["AC-3"],
  "tags": ["smoke", "chat"],
  "testbed": "chat",
  "vars": { "text": "hello ${run.id}" },
  "setup": [
    { "include": "common/login.json", "as": "alice" },
    { "include": "common/login.json", "as": "bob" }
  ],
  "steps": [
    { "actor": "alice", "surface": "gui", "do": "tap", "target": { "id": "chat-bob" } },
    { "actor": "alice", "surface": "gui", "do": "type", "target": { "id": "message-input" }, "text": "${text}" },
    { "actor": "alice", "surface": "gui", "do": "tap", "target": { "id": "send" } },
    { "actor": "bob", "surface": "gui", "wait": { "visible": { "text": "${text}" } }, "timeout": "10s" },
    { "component": "db", "surface": "sql", "expect": { "query": "select count(*) from messages where body = :text", "equals": 1 } },
    { "checkpoint": "bob-received" },
    { "actor": "bob", "surface": "gui", "judge": "The new message is shown as an incoming bubble with the sender's name" }
  ]
}
```

## 10. Evidence and verdict (decided)

### Verdicts

Step verdicts: `pass`, `fail`, `unverified` (missing capability, or a `judge` step in a run without
`tester`), `error` (the testbed or a driver broke, not the product).

The key distinction is **product failure vs testbed failure**. A readiness timeout, a crashed driver,
a template that no longer starts is `error`: it says nothing about the product and must never be
reported as a bug.

Scenario verdict, first match wins: any `fail` → `fail`; any `error` → `error`; any `unverified` →
`unverified` (with the reasons); otherwise `pass`. A step after a failed or errored one is not run
and is listed as `not reached`.

Run verdict and runner exit code:

| Exit | Verdict | Meaning |
|---|---|---|
| 0 | PASS | every scenario passed |
| 1 | FAIL | at least one product failure |
| 2 | ERROR | no product failure, but the testbed or a driver broke |
| 3 | PARTIAL | no failures or errors, some steps unverified |
| 4 | INVALID | invalid template, scenario or arguments; nothing ran |

Priority: a product failure (1) is never hidden by a later testbed error or interruption.

A `judge` step decided by `tester` is marked `judged` with the criterion, the reasoning and the
evidence it looked at, so a reader knows it is a model's judgement, not a script's check.

### Flaky results

- A failed scenario is re-run once automatically, after a full reset of the instance. Deterministic,
  no LLM.
- Fails twice → `fail`. Fails then passes → `pass` marked `flaky`, never silently green.
- Flaky marks are appended to a ledger next to the evidence (`.claude/testbeds/runs/flaky.json`,
  never committed: a tracked file changing on every run would dirty the tree). A scenario flaky in
  several runs is reported to `tester` for triage: an unstable wait or selector is fixed in the
  scenario, a real race is a bug.
- An `error` is not re-run blindly: the runner reports the failing component and stage (build, start,
  readiness, driver) so `testbed-builder` can repair the template.

### Evidence

Collected per run:

- Run manifest: template and its content hash, instance id, matrix values, variables (secrets
  redacted), the driver bound to each surface and the capabilities it lacked, tool versions, timings.
- Per step: verdict, duration, the action as executed (resolved target, how it was resolved:
  id / text / label / coordinates).
- GUI: screenshot plus element tree at every `checkpoint` and on every failure; video per GUI actor
  for the whole scenario.
- API and stores: request and response of each API step, the query and result of each store step.
- Logs of every component for the scenario's time window; crash and ANR reports.

Retention: a passed scenario keeps the manifest, step list and checkpoint screenshots; videos and full
logs are kept only for failed, errored and flaky scenarios. A size cap per run; the oldest runs are
pruned first.

Secret redaction: the runner knows the secret values it injected and removes them from every text
artefact (logs, API bodies, manifest) before writing.

Location: evidence never goes to git. Runs live in `.claude/testbeds/runs/<run-id>/` (git-ignored by
the runner). What is committed inside a task is only the summary (`result.json` and the report), which
links to the run folder.

### Outputs

- `result.json`: the machine-readable run (verdicts, reasons, evidence paths), what `verifier` and the
  pipelines read.
- `report.md`: the human report — run verdict, what was unverified and why, failures with their
  evidence, suspicions from the heuristic oracle (section 11), flaky list, testbed errors.
- Bug report (written by `tester`, one per finding): title; severity (blocker, critical, major, minor,
  trivial); in scope of the task or not; steps = the scenario id, so it reproduces with one command;
  expected, with the oracle reference (AC, design frame, baseline); actual; evidence links;
  environment (template hash, drivers, matrix values); frequency (e.g. 2 of 2 runs).

## 11. Oracle (decided)

The oracle is what tells `tester` that a behaviour is right or wrong. Two principles:

1. Explicit requirements when they can be found — and always their **latest** version.
2. When there are none, a heuristic oracle: the action roughly did what it promised, nothing on the
   screen broke, nothing unexpected happened.

### Oracle snapshot

Before testing, `tester` compiles `oracle.md` for the run: a list of expectations, each with an id,
its source (path or URL), the source's version or revision, its last-modified date and when it was
read. Areas with no explicit source are listed as gaps ("no requirement for X → heuristic oracle").
Every verdict and every bug report cites the oracle entry, so it is always clear which version of
which document a finding was judged against.

### Freshness — the main rule

A stale source is worse than none: the agent confidently reports correct behaviour as a bug.

- Sources versioned with the code win over external ones: a spec, requirements or test plan in the
  repository on the branch under test matches the build by construction.
- An external page (wiki, Confluence and the like) is never taken as found. Before using it, check for
  a newer version: its revision and modification date; newer pages with the same or a similar title;
  child and sibling pages ("v2", "new", "actual"); labels and banners such as "deprecated",
  "archived", "see the new version"; what the task's ticket links to. The page linked from the task's
  own ticket is preferred over one found by search.
- Precedence, newest and most specific first: the task statement → the task's ticket → specs and
  requirements in the repository → external documentation → design. A newer, more specific source
  overrides an older, general one; the override is recorded in `oracle.md`.
- Conflict that precedence cannot settle (two current sources disagree, text disagrees with design):
  never pick silently. The affected checks become `unverified: oracle conflict`, and the report lists
  both sources with versions for the developer to decide.
- Unreachable source (connector not authorised, page removed): reported as `oracle source
  unavailable`; the area falls back to the heuristic oracle with that note.
- Across runs the snapshot is reused only while every source's version is unchanged; a changed
  version means re-reading it.

### Heuristic oracle (no explicit requirement)

Two strengths, kept apart in the report:

**Universal invariants — a failure even without requirements:**

- crash, ANR, unhandled exception, server 5xx, error-level log lines caused by the step;
- stuck state: endless loading, blank screen, a control that does nothing;
- broken rendering: clipped or overlapping text, content off screen, raw placeholders (`null`,
  `undefined`, `%s`, untranslated resource keys);
- broken navigation: back does not return, a dead end with no way out;
- lost data: what was saved is gone after reload, restart or relogin;
- inconsistency between roles or surfaces: the sender sees the message as sent, the receiver never
  gets it; the UI says "saved", the store has nothing.

**Plausibility — a suspicion, not a failure:**

- the action's effect roughly matches what the control promises ("Save" saves, "Delete" removes,
  "Send" sends);
- nothing unexpected happened: no extra screens, duplicate submissions, unrequested side effects;
- behaviour is consistent with the rest of the product and with the previous release (behaviour
  baseline, when one exists).

Suspicions go to the report as `suspect` with the reasoning and evidence. They never fail a run on
their own and never go back to `implementer` automatically; the developer decides. Invariant
violations are ordinary `fail`s.

## 12. Kinds of checks (decided)

Selection criteria: what a manual tester does day to day, what the model (sections 4, 9–11) already
supports, and what the baseline drivers can do. Most kinds are not new mechanisms: they are scenario
tags, run modes or step types. Only two need new mechanics (marked).

### First version

| Kind | How it is expressed |
|---|---|
| Functional end-to-end by acceptance criteria | scenarios with `covers: [AC-…]` |
| Regression | all recorded scenarios of a testbed |
| Smoke | tag `smoke`, run first and fast (`run --tags smoke`) |
| Exploratory | `tester` exploring a live instance, findings saved as scenarios |
| Multi-actor and cross-component | roles and one timeline (section 9) |
| Negative and edge cases (invalid input, limits, empty states) | scenarios and exploration |
| App lifecycle: background and return, rotation, process death, restart, relogin | step types (`background`, `kill`, `restart`) |
| Resilience, basic: network offline or slow on a client, a component killed or restarted, a dependency answering errors through a mock | step types (`network`, `kill`, `restart`) and mock components |
| Configuration matrix: device profiles, OS versions, locales, theme, font size | `run --matrix`, bounded by machine resources |
| Localisation: untranslated keys, text overflow | heuristic-oracle invariants plus the locale matrix |
| Install, permission grant and denial paths, deep links, test pushes | step types, where the driver has the capability |
| Passive timings: step and screen latency recorded as evidence | evidence only, no thresholds |

### Later, high value

| Kind | Why later |
|---|---|
| Visual comparison against baseline screenshots and design frames (**new mechanics**) | needs tolerance, masks for dynamic areas and baseline approval; until then design conformance is a `judge` step |
| Upgrade: install the previous release with data, update, data and session intact; database migration on a data copy (**new mechanics**) | needs prepared old builds and data snapshots in the template |
| Accessibility audit (labels, touch target size, contrast, screen reader order) | depends on a driver capability |
| Deeper fault injection between services (latency, dropped connections, partitions) | needs a proxy component in the template |
| Performance thresholds (start-up time, frame drops) | needs stable measurements first; timings are already collected |
| Cross-platform consistency (the same flow on Android and iOS) | depends on iOS drivers |

### Out of scope

| Kind | Why |
|---|---|
| Desktop applications (any desktop GUI, native or web-based) | excluded by decision; the model does not preclude a desktop surface later |
| Load and stress testing | a separate discipline with its own tools; not a manual tester's job |
| Security testing beyond the invariants | needs dedicated tools and an explicit mandate; leaking secrets into logs is already an invariant |
| Real-device and vendor compatibility | no real hardware inside a testbed |
| Long soak runs | not a manual tester's job; cost |
| API contract tests | already the developer's L2 level in the stack layers |

## 13. Driver discovery (decided)

v1rus never knows a concrete tool. The dependency is inverted: v1rus publishes a neutral **testbed
driver protocol**, and a tool becomes a driver by describing itself in that protocol. A new tool on
the machine is picked up without any change to v1rus.

### Two kinds of drivers

1. **Native driver**: an executable that speaks the protocol. Best option for tools whose authors want
   to support testbeds.
2. **Mapped MCP driver**: a descriptor file that maps protocol capabilities to the tools of an existing
   MCP server. The tool itself does not change; only the mapping is written. More fragile (tool names
   and arguments may change), so the runner checks the mapping against the server's tool list before
   use.

The runner is a script without an LLM, so a driver used in deterministic runs must be reachable
without the agent: a CLI for native drivers, or a stdio MCP server that the runner talks to with a
small stdlib JSON-RPC client for mapped ones.

### Protocol (draft)

Native drivers are executables named `testbed-driver-<name>` (the pattern of `git-*` and `kubectl-*`
plugins), JSON in and out:

| Command | Returns |
|---|---|
| `describe` | protocol version, name, version, surfaces served (`mobile-gui`, `web-gui`, …), platforms, capabilities, limits (e.g. max parallel instances), optional MCP server the agent may use to look around |
| `check` | readiness of the machine: what is missing and how to install it |
| `start --instance <id> --spec <json>` | started device or session per role, with handles |
| `act` / `observe` / `wait` | the step result with evidence paths |
| `reset`, `stop` | instance state |
| `cleanup --label <task-id>` | removes everything left with that label |

Capability names come from section 4 (act, observe, wait, conditions and faults…), refined per
surface type.

### Discovery order

1. **Project choice**: `.claude/testbeds/drivers.json` (preferred driver per surface, optional
   settings). The project may also say it in its `CLAUDE.md`; the JSON is what the runner reads.
2. **Registered descriptors**: `~/.config/testbed-drivers/*.json` (user level; a tool's installer can
   drop one there, or `v1rus-testbed driver add <file>`) and `.claude/testbeds/drivers/*.json`
   (project level). A descriptor names the executable or the MCP server and, for mapped drivers, the
   mapping.
3. **PATH scan** for `testbed-driver-*` executables.
4. **Baseline driver** for the surface (always present).

For every candidate the runner calls `describe` and `check`, keeps those that serve the surface and
pass `check`, and picks the one that covers the most capabilities the run's scenarios need; the
project choice wins when it passes `check`. The choice, the rejected candidates with reasons, and the
capabilities left uncovered go into the run manifest. `v1rus-testbed drivers` prints the same table
for a human.

The agent learns about a driver's own MCP server (for looking around) from `describe`, not from v1rus
rules.

## 14. Remote testbeds (decided)

"Remote" means part or all of the testbed runs off the developer's machine. Four different cases:

| Case | Example | Difference from local |
|---|---|---|
| Shared existing environment | the company's dev / stage / QA server used instead of a local backend | others use it: no reset, no kill, no test-data pollution; needs access (credentials) |
| Per-branch preview environment | CI deploys the branch to Kubernetes | belongs to the task but is controlled only through CI or the cluster |
| Remote compute for an own testbed | emulators and containers on a server (not enough RAM locally) or in CI | the same local testbed on another machine; needs access, may cost money |
| Device farm | cloud real-device services | real hardware, but paid, slow, limited control |

Decision: none of them in the first version, except one cheap case kept in the model — the
**external component**: `source: external` with the address of an already running service. The
testbed acts on and observes it but does not manage its lifecycle; steps that need reset, `kill` or
`restart` on it become `unverified`, like any missing capability. In the first version it is used
only with what is reachable without secrets, or with secrets the developer has put into environment
variables. Remote compute and CI wait until local resources become the bottleneck; preview
environments until a project that has them; device farms together with real hardware (out of scope).

## 15. First prototype (decided)

The prototype must prove the model is general: backend, web and mobile, and all of them together.
Desktop is excluded. Four slices; each works on its own and proves one part of the design. Each slice
is its own branch with tests in `tests/`, like missions; `v1rus-core` gets a minor version bump (new
script, skill, agents, command; nothing breaks).

1. **Core and backend.** The whole runner: `validate`, `up`, `down`, `run`, `status`; placeholders,
   instance labels, orphan cleanup; verdicts and exit codes, the flaky re-run, `result.json` and
   `report.md`. Surfaces without GUI: `http` (stdlib `urllib`), `cli`, `files`, `logs`, `sql`.
   Components: plain processes, `compose` (`docker compose -p <instance>`, so the slice works on real
   projects) and `external`. The default tests need no Docker: a demo service on stdlib
   `http.server`, so the tests run anywhere, including the mirror CI on Python 3.9. Two roles and one
   timeline on the demo service (a small chat over HTTP).
2. **Driver protocol and GUI surfaces.** The `testbed-driver-*` protocol with discovery (section 13)
   and a baseline driver per GUI surface: `web-gui` first (headless browser from the provisioning
   ladder; fast, stable tests, the easiest place to debug the protocol), then `mobile-gui` (`adb` /
   `emulator`). Baseline drivers speak the same protocol as external ones. An external mobile driver
   is checked on one scenario: chosen when present, the baseline used when absent.
3. **The combined testbed — the acceptance test of the whole design.** One testbed, one scenario
   across everything: an admin approves an order in the web panel → the backend changes the status
   and logs the event → the database holds `approved` → the mobile client shows the new status.
   Passing on baseline drivers and on external drivers proves the model.
   **Agent spike (right after slice 1, before slice 2).** `tester` on a real project with the
   existing web/mobile MCP tools, no own driver: measure findings, false positives and tokens per
   area, and define the "95–99%" metric (share of a manual checklist covered and defects found versus
   a manual pass). Slices 2–4 are re-planned from the result.
   **Seeded bugs make the spike measurable.** At least 30 defects, generated mechanically rather
   than hand-picked by the same model (wrong status, missing permission check, lost update, broken
   empty state, a race between roles, …), planted in the demo service behind a switch or injected by
   a mock component without rebuilding the product; several runs per configuration — with 5–10 bugs
   one find moves recall by 10–20 points and no comparison means anything. Separately, defects are
   seeded into the tester's own work (a status-only assertion, an expected value taken from the code,
   a skipped requirement, a false `pass` on `judge`): product bugs measure the whole chain, these
   measure the reviewers. Measured:
   - recall (share of seeded bugs found, per run and for the union of runs), the false-fail rate,
     verdict agreement (the same evidence judged twice gives the same verdict);
   - independence from the developer (section 21): interruptions per run and the share of reported
     bugs that turn out false;
   - the marginal value of review: no reviewer / one reviewer / one reviewer plus a second model
     family. More reviewers are added only for a significant recall gain at their cost.
   Two runs that design different scenarios are not instability: exploration is expected to vary;
   verdicts are not.
4. **Agents.** `testbed` skill, `testbed-builder`, `tester` and `test-reviewer` agents, `/testbed` command,
   SessionStart hook; the first real QA pass on a real project: the builder assembles the template
   itself, the tester explores and writes a report.

Still to choose: the demo mobile app for slice 2 (it must not come from a work project) and the real
project for slice 4.

## 16. Footprint on the rest of the harness and on session context (decided)

### What changes in the harness

Only additions to `v1rus-core` at the start (later, baseline drivers and skills in stack layers):

| New | Existing files touched |
|---|---|
| `scripts/v1rus-testbed`, `skills/testbed/`, `agents/testbed-builder.md`, `agents/tester.md`, `commands/testbed.md`, a SessionStart hook script | `hooks/hooks.json` (one more SessionStart entry), `plugin.json` (minor bump), README |

Untouched until the integration decision (section 7): `v1rus-workflow`, `check`, `verifier`,
`feature-pipeline`, `/feature`, `/bugfix`, the charter. Things to verify while building, not to
change: `secrets-guard` must not block the runner's own secret resolution, `git-guard` is not
involved (the runner never commits), the mirror sync carries the new files and the runner stays
Python 3.9 compatible.

### Session context

- **Always loaded:** only the descriptions of the new skill, three agents and one command — a few short
  lines, each within the 300-character description budget the checker enforces. The charter gets
  nothing at the start.
- **SessionStart hook:** prints only when instances from earlier sessions are left over; otherwise
  empty output, zero cost.
- **On demand:** the `testbed` skill body loads only when a testbed is actually used.
- **Heavy work stays out of the main session:** `tester` and `testbed-builder` run as subagents, so
  screenshots, element trees, logs and exploration stay in their context; the main session receives
  the report summary. A long QA pass can run as a mission in the background.
- **Evidence stays on disk:** the runner prints a compact verdict and paths; an agent opens only the
  evidence it needs, element tree before screenshot.
- **Budget, measured 2026-12-11:** always-on descriptions of `v1rus-core` ≈ 1.9k tokens, charter
  ≈ 0.7k. The testbed adds about 0.25k (four descriptions of ~250 characters): +13% to core,
  ≈ +7% to a KMP install, ≈ +2% to a fullstack install. Constraints to keep it there: one skill, not
  several; stack layers ship drivers as scripts (zero context) and fold testbed knowledge into their
  existing `*-testing` skills instead of adding new skills.
- **No MCP server added by v1rus** (CLI first, section 5), so no tool list grows in every session. A
  driver's own MCP server is the user's configuration, not the testbed's.

## 17. Autonomy (decided)

The testbed works on its own like a mission: it never stops at the first error and never waits for a
person mid-run. Every level degrades instead of stopping and puts what it could not do in the report.

| Level | On a problem |
|---|---|
| Runner, scenario | a failed or errored scenario ends only itself; the instance is reset (dead components restarted) and the next scenario runs; only an unrecoverable testbed ends the run, with a report of everything that did run |
| Runner, step | missing capability or judgement → `unverified`, the scenario goes on |
| `testbed-builder` | a testbed that does not come up is repaired from the error (component and stage) and retried, a bounded number of times; still broken → that part is reported as untestable, the rest is tested |
| `tester` | a bug does not stop exploration: it is recorded and testing goes on; an area it cannot reach is parked and reported, like a blocked mission step, while the other areas continue |
| Long QA pass | runs in the background on the mission runner (fresh session per area, usage-limit and network waits, resume), so it survives limits and outages |

What still needs a person is only what is collected up front: system-level installs (provisioning
ladder step 4) and secrets the agent may not acquire. Neither stops a run in the middle: the affected
parts are worked around (fakes, mocks) or reported as unverified.

## 18. Runtime cost (estimates, to be measured in slice 4)

| Who | When | Order of tokens |
|---|---|---|
| Runner (regression, smoke, matrix) | every run | 0 — no LLM |
| `verifier` reading a run result | when a pipeline calls the runner | ~5–15k per run |
| `judge` step decided by `tester` | per step | ~3–6k (screenshot or tree + criterion) |
| `testbed-builder`, first template | once per project | ~50–200k |
| `testbed-builder`, repair | when `up` breaks | ~10–50k per repair |
| `tester`, oracle snapshot | per QA pass | ~10–50k (reading requirements) |
| `tester`, exploration | per area of a QA pass | ~0.2–1M input (each action re-sends the context; prompt caching makes most of it cheap), a few tens of thousands output |

The exploration line dominates; everything else is small. Levers that keep it down:

- Recorded scenarios replace exploration over time: a found bug or covered flow becomes regression that
  costs nothing to re-run.
- Element tree before screenshots (tens to hundreds of tokens vs thousands), screenshots only at
  checkpoints and failures.
- One fresh session per area (mission-style) keeps each context small instead of one session growing
  across the whole app.
- `tester` runs on a mid-size model by default; the strongest model only for judgement-heavy areas.
- A cost cap per QA pass (the mission runner's budget), and exploration scoped to the changed area
  inside pipelines (section 7).

## 19. Token economy (decided)

Same architecture as missions: a deterministic Python supervisor does everything code can do; models
run in short, narrow sessions only where meaning or judgement is needed. The model does not click
through the app — the script does.

- **Invariants checked by code**: crashes and ANRs from logs, 5xx from captured responses, `null` /
  `%s` / raw keys from the element tree, endless loading (screen unchanged for N seconds), navigation
  dead ends, role inconsistency via store checks. Free, on every step. Models keep only plausibility
  and conformance to requirements.
- **Script crawl** (`v1rus-testbed explore`): taps every actionable element, builds a screen graph,
  runs invariants per screen. Never on `external` components (they cannot be reset and may be shared):
  mutating steps against them need an explicit opt-in. Destructive actions are allowed because the instance is disposable and
  reset afterwards. Screens are deduplicated by fingerprint; depth and time limits.
- **Scenario-first**: a model writes a whole scenario from requirements (text → JSON, one short call),
  the runner executes it, the model sees only the result and failed steps.
- **Short sessions from the supervisor**: narrow tasks ("check AC-3 on screen X", with its summary and
  oracle entry) as fresh `claude -p` sessions; context never grows; limits and outages survived like
  a mission.
- **Compact screens**: interactive elements and text with stable ids (100–300 tokens), diffs after an
  action, seen screens referenced by fingerprint.
- **Batched `judge`**: judgement steps collected with evidence and decided in one session.
- **Cache across runs**: screen graph and oracle snapshot keyed by build and source versions; only
  what changed (git diff, changed requirement versions) is explored again.
- **Model tiers with escalation**:

| Tier | Who | Does |
|---|---|---|
| 0 | script | crawl, screen graph, invariants, replay |
| 1 | cheap model | unblocks the crawler (plausible form input, test accounts from the template), names screens, turns recorded paths into scenario steps (actions only), picks the next unexplored branch |
| 2 | mid model | writes scenarios from requirements, drives goal-directed multi-step flows |
| 3 | strong model | oracle conformance, `judge` steps, triage and severity, conflicting requirements |

  A tier that makes no progress in N actions hands the task up. **A cheap model never issues a
  verdict**: pass/fail comes from a script check or the strong model. Assertions in a scenario are
  deferred verdicts of every future regression run, so they are written by tier 2 or above; a tier 1
  model may record the actions of a path, never what is expected of it.

Slices 1–2 lay the foundation (invariant checks in the runner, compact screen summaries in the driver
protocol); the rest belongs to slice 4. Expected effect: exploration from hundreds of thousands of
tokens per area to tens of thousands — an estimate to be measured.

## 20. Review findings folded in (2026-12-11)

A red-team pass on slice 1 and a critic pass on the whole design. Slice 1 requirements absorbed the
red-team findings (reset re-seeds roles, variable scoping and escaping, pid start-time checks and
instance locks, secret leaks through `${env:}` and encodings, exit-code priority, port registry,
log offsets, SQLite URIs, argv-before-substitution, lane-local captures). From the critic the
developer chose: keep the own manifest and scenario format, add the `compose` source to slice 1, and
run an agent spike right after slice 1. Also adopted: flaky ledger out of git, log-pattern invariants
as suspicions by default, exit code 4 for invalid input, no silent weakening by `testbed-builder`,
no crawl on `external`, external URLs only via `${env:}`, the SessionStart report folded into
`mission-hooks.py`. Rejected: Robot Framework (pip dependency, no `unverified`), adapters to
Hurl/Playwright/Maestro as primary executors (tool dependence).

A QA engineer's review and a critic pass on it (2026-12-12). Adopted:
- Test design in section 6 (charter and done criterion, techniques, expected values from the oracle,
  assertion strength, no weakening on repair, anti-examples instead of golden examples).
- Seeded bugs as the spike metric (section 15), assertions only from tier 2+ (section 19).
- **A second look at serious fails**: a fail of severity blocker or critical, before it is reported
  or handed to `implementer`, is re-checked once in a fresh context that derives the expected value
  again from the oracle source (not from the first verdict or the evidence alone). It targets the main
  source of false fails — a stale or misread requirement. Other fails are not re-checked: the flaky
  re-run already covers non-determinism.

Second QA round and a four-agent adversarial pass on it (critic, red-team, a QA-lead review by ISTQB
practice, a research pass on multi-LLM review), 2026-12-12. Findings: a box is a category of test
design techniques and of what the tester knows about the system, not a reviewer role; LLM errors are
strongly correlated (one model in three roles is not a consilium; diversity comes from another model
family, other information or other evidence); a white-box reviewer contradicts "expected values only
from the oracle"; reviewers that approve on their own either block forever or rubber-stamp. Everything
below is internal machinery of the system — the developer never reads or approves it (section 21).
Adopted:
- **Oracle review** before any test: completeness, contradictions and testability of `oracle.md` —
  the cheapest check, and the oracle is the main source of false fails.
- **Risk-based strategy** (`strategy.md`, written by the tester per QA pass): areas ranked by product
  risk; per risk class an intensity (smoke / standard / thorough), the mandatory techniques and the
  test types in scope; what is deliberately not tested (residual risk).
- **Entry and exit criteria** per QA pass and area, not per task (there is no pipeline integration,
  section 7), checked by the script wherever possible. Entry: oracle collected and fresh, conflicts
  listed, template valid, required capabilities present, smoke green. Exit: every oracle entry of the
  area covered, no open blocker or critical, the `unverified` share under a threshold. A failed entry
  criterion never waits for a human: the area becomes `unverified: not ready` with the reason and the
  rest continues.
- **Test conditions** (`conditions.md`: condition → oracle entry → technique → risk class) between the
  oracle and the scenarios; test-design gaps are cheapest to catch there.
- **One reviewer**, fresh context, three checklists (requirements completeness, techniques applied,
  changed paths per the diff — not expected values). It reviews the conditions and every scenario
  entering regression; this gate moves from slice 4 to the spike. It returns findings with the
  severity scale of section 10, never an approval: the exit criteria decide. One round of
  "finding → tester fixes"; what is still open becomes `disputed` in the report. The supervisor
  script, not a model, stops the loop.
- **Defect ledger** next to the flaky ledger: fingerprint deduplication across runs; a fix closes a
  defect only after its scenario and the affected regression pass (confirmation test).
- **Traceability from the runner**: requirement → scenarios → result → defects from `covers` and
  `oracle.md`, uncovered entries listed in `report.md`; zero tokens. Every report has a "not tested,
  by type" section, and the 95–99% metric counts only the types in scope.
Not adopted: three reviewers per black / grey / white box (decided by the spike measurement, and then
grown towards another model family or other evidence, not more roles); self-approval by reviewers;
a separate business-logic validator agent (it duplicates tier 3 and the second look); ceremonies that
exist to coordinate people. (A severity / priority split was rejected here at first; reversed on
2026-12-12 by the developer, section 22: the tester proposes both, the developer validates.)
Still deferred: runtime coverage against the diff in the stack layers (the deterministic replacement
for a white-box reviewer), cross-model `judge` if the spike shows unstable verdicts.

Still open from the critic: overlap with stack-layer E2E guidance (Node: supertest/Testcontainers,
React: Playwright) — the testbed is the system level above them; reconcile when integrating with the
pipelines (section 7).

## 21. The developer is a recipient, not a participant (decided)

The system is built to run without the developer, who is not a tester. Full QA practice is used only
as internal machinery: agents write the artefacts, scripts check them, the developer never reads,
approves or maintains them. Because no human sits inside, the internal checks matter more, not less:
in a QA team a person catches a false pass at acceptance; here nobody would.

A practice is adopted only if it (1) replaces a decision the developer would otherwise make, (2) runs
without the developer, and (3) measurably improves the result on seeded bugs (section 15).

The contract with the developer:
- **Input**: "test this feature / this project", or nothing (a standalone pass).
- **Output**: one short report written for a developer, not for QA: what was checked; what is broken
  (steps, evidence, the likely place in the code); what could not be checked and why; how confident
  the system is.
- **Asking the developer**: only when nothing else works — missing access, or requirements that
  conflict so that the choice changes the result. Everything else is decided and logged.
- **Measured** in the spike: interruptions per run and the share of reported bugs that are false.
  Every false bug is the developer's time, that is, dependence on the developer.

## 22. Where findings go (decided)

Having access is not permission. The system writes only where the project allowed it; everything
else stays local. Writing to an outside system is an outward-facing action under the charter, never
done just because a token exists.

- **Configured once per project** (`.claude/testbeds/sinks.json` or the project's CLAUDE.md). Nothing
  is discovered: what is not listed does not exist. Same principle as drivers (section 13).
- **A mode per sink**: `off` (do not touch, even with access); `draft` (the issue is prepared in full —
  title, steps, expected and actual, logs, screenshots — and not sent; the developer files it if they
  want; the default for any tracker); `create` (filed by the system).
- **The local tracker** (Houston, a separate private project `v1rus-dev/houston`, design in its
  `docs/design.md`): one service per machine with projects, tasks and
  defects and a web UI where the developer validates findings. It is the default sink (`create`, it is
  local). The tester proposes severity and priority with reasons (changed 2026-12-12 at the
  developer's request); triage, overrides and rejections come back as calibration and as the measured
  false-bug share (section 21). Defects from a feature pass (section 23) attach to the task of the
  branch.
- **The testbed's own run ledger is always on**: fingerprint → defect id in the tracker or in an
  outside sink, so a finding is never filed twice; without a tracker the findings stay in the run
  report only.
- **Outside tracker adapters** (Jira, Linear, GitHub, …) are external and speak a protocol, like
  drivers; the harness depends on none of them. Off-the-shelf agent trackers (beads, Backlog.md,
  kata, Trekker, git-bug, Beaver Backlog; checked 2026-12-12) were considered as the local tracker and
  rejected: task queues without severity, evidence, deduplication, confirmation closing or feedback
  to the tester. Any of them can still be an outside sink.
- **Screenshots and video** come from the evidence folders (GUI drivers, slice 2). Text secrets are
  redacted; a picture is not: a token or personal data on screen stays in the image. Fine locally;
  outside sinks attach images only in `draft` unless the project opts in.
- Data from a work project never goes to a personal outside service (for example a personal
  repository's issues): for such projects only the local tracker and `draft` are used.

Order: the run ledger with slice 4 agents; the local tracker on its own schedule (Houston's
`docs/design.md` section 12); outside adapters later.

## 23. Scope: whole application or one feature (decided)

Two modes of one QA pass; the machinery is the same, only the selection differs.

| Mode | Input | Explored by `tester` | Regression (runner, no LLM) |
|---|---|---|---|
| `full` | nothing, or "test the project" | every area, ranked by risk (strategy) | all scenarios |
| `feature` | a feature: acceptance criteria / a spec, a branch diff, or both | the feature's areas only | smoke + the feature's areas + their neighbours |

- **Areas are declared in the template** (`areas.json`): area id → source path globs, screens or
  endpoints it owns, `depends_on` (other areas). Scenarios already live under `scenarios/<area>/`.
  The tester proposes the map on first use; the script keeps it honest (a changed path that matches
  no area is reported).
- **Selecting the feature** (script, zero tokens; `v1rus-testbed select --base <ref> [--covers AC-…]`
  prints the plan): target areas = areas whose paths the diff touches ∪ areas of scenarios that
  `covers` the given criteria. Neighbours = areas that `depends_on` a target, plus areas sharing a
  changed path (shared code). Everything else is out of scope.
- **Intensity**: target areas get the full test design (section 6) and exploration; neighbours get
  regression and a bounded script crawl of their screens (section 19), no exploration — this is the
  "what the feature might have broken" ring; the rest is not run.
- **Widening, never silent**: a diff in code no area owns (core modules, build, DI, migrations)
  widens regression to all scenarios — cheap — while exploration stays on the targets. A feature with
  no areas yet (new screens) becomes a new area created in the same pass.
- **Report**: the "not tested" section lists the out-of-scope areas by name, so a feature pass is
  never mistaken for a full one. Defects are tagged with the feature (branch or spec id) and the
  area; a defect found in a neighbour is marked "possibly caused by this feature" and one in
  out-of-scope code seen in passing is marked pre-existing.
- **Runner**: `run --scope feature --base <ref>` and `run --area <id>` (repeatable) on top of the
  existing `--scenario` / `--tags` filters.

## 24. Open questions

1. Requirements for concrete drivers (derived from the protocol in section 13; kept outside this
   repository when a driver is a work project).
