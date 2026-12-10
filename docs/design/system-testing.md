# System testing on testbeds (design notes)

Status: discussion, nothing implemented. Started 2026-12-11.
Naming: "testbed" (chosen over "stand", "sandbox" — clashes with the Claude Code Bash sandbox — and
"test environment" — clashes with shared QA servers in projects).
Goal: let the harness run complex checks on assembled systems ("testbeds") that it builds itself, and
ideally replace 95–99% of a manual tester's work.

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
4. Running the real app is formalised only as "visual match reviewed manually"; device automation
   available through MCP is not used by the rules.
5. When a network, device or service is missing, the pipeline works around it (fakes, skipped
   tests) instead of assembling it.

## 2. Roles

| Role | Does | Viewpoint | In the harness today |
|---|---|---|---|
| Developer | unit/integration tests of their own code (L0–L2) | white box | yes |
| Automation engineer | deterministic scenarios on an assembled system, regression | black box, scripted | almost none (per-stack E2E, no testbed) |
| Manual tester | test design, exploration, judging right vs wrong, triage, bug reports | black box, thinking | none |

The testbed is the shared ground for the last two roles. They form a loop: the tester finds an issue →
the finding is recorded as a deterministic scenario → the scenario joins regression. The 95–99% goal
is for the pair: without the automation side every run goes through an LLM (expensive, unstable);
without the tester side nothing new is ever found.

## 3. Definition of a testbed

> A **testbed** is a system of several running components that the agent assembles itself and drives
> fully automatically. In it one or more applications — including several instances of the same
> application in different roles — run together in near-real conditions; the agent acts on them and
> observes the result without a human.
>
> A testbed is defined by a **template** (description + prepared artefacts). Every task gets its own
> isolated **instance**. A template is either persistent (lives in the project) or temporary (only
> for one task).

Parts:

| Part | What it is |
|---|---|
| Subjects | one or more applications checked together and in interaction (two clients in one chat, mobile app + web admin, client + server, one plugin in two agent hosts) |
| Surroundings | what the subjects depend on: real, fake or simulated (emulator, mock server, database, file system) |
| State | initial data, configs, accounts, preconditions |
| Control | how the agent acts on each subject: UI, API, CLI, files, events |
| Observation | where the agent sees the result: logs, screenshots, output, files, metrics, side effects |
| Lifecycle | build, readiness check, reset to the initial state, teardown |

Boundaries (agreed):

- A testbed is a system, not a test. A unit test with fakes, however large, is not a testbed. Marker:
  several separately running, connected components.
- No human inside. Every control and observation channel is automated. A part that cannot be
  automated is replaced by a simulator; if that is impossible it drops out of the testbed and is
  reported as unverified.
- The agent builds it, from the project's code and configs.
- Multiple instances of one application in different roles are a target case. Each instance has its
  own identity: account, data, emulator serial or container. The template names roles
  ("user A", "user B"), not just applications.
- Each task gets its own copy. "Persistent" means the template and prepared artefacts (built images,
  emulator snapshots, seeded DB dumps) survive and the next start is fast; the running instance is
  always per task, isolated by ports, container names, serials and data directories, every resource
  labelled with the task id.
- Resources: the agent checks free CPU, RAM and disk before starting; if parallel copies do not fit
  it queues or serialises them, and records each such decision in the report.

### Tool provisioning ladder

The agent may install what it needs, in this order, stopping at the first step that works:

1. Already installed → use it.
2. Container → for whatever runs well in one: services, databases, browsers, CLIs.
3. Harness user-space cache (e.g. `~/.cache/v1rus/toolchains/`) → SDKs, emulator images, browser
   binaries, specific JDK/Node versions. Official sources only, checksums verified, versions written
   to the testbed manifest.
4. System-level installs (sudo, package manager, drivers, KVM) → never by the agent. It collects them
   up front and hands the developer ready commands once, then works without stopping.

Rejected alternatives: install anything (pollutes the machine, needs sudo which `git-guard` blocks,
not reproducible); only what is installed (blocks on a fresh machine); everything in containers
(Android emulator heavy, iOS simulator impossible outside macOS, GUI/GPU hard).

## 4. Mobile part: an external device driver

A dedicated mobile device tool can serve as the testbed's **device driver**, not as the testbed itself.
v1rus defines an abstract driver contract; the concrete tool (a dedicated driver, mobile-mcp, plain
adb) is named in the target project's `CLAUDE.md`.

Driver contract (draft): start N devices from a profile; install and launch a build; prepare state
(clear data, locale, theme, permissions, time, location, login); control (tap, text, gestures,
deep links, test pushes); observe (screenshot, element tree, logs, crashes, video, structural diff);
deterministic scenarios with semantic assertions and variables/secrets; headless CLI with an exit
code and a report path; recording a scenario from the agent's own actions.

Capabilities a driver needs for this goal and that are typically missing from a "compare two builds"
tool:

1. Multi-actor: more than two devices, different roles, independent per-device scenarios with sync
   points ("A sent → B waits for the message"), instead of lock-step identical steps.
2. Parallel isolated instances, one per task.
3. Network conditions (offline, slow, drop mid-request) and interruptions (background, process death,
   incoming call), font scale, screen reader.
4. Comparison against a reference (design mock-ups, previous-release screenshots), not only against
   another build.

Backend, mocks and other non-mobile components are assembled by v1rus, not by the driver.

## 5. Manual tester replacement map

| Tester activity | Who covers it | Feasibility |
|---|---|---|
| Test design from requirements (classes, boundaries, negatives) | `generate-test-plan`, extended to system level | high |
| Regression / smoke by checklist | deterministic scenarios (mobile driver, Playwright) | high |
| Configuration matrix (screens, OS versions, locales, theme, font) | testbed + matrix runs | high, bounded by resources |
| Network, interruptions, process death, permissions | driver capabilities | high |
| End-to-end (data reached the backend and the admin panel) | multi-application testbed | medium–high |
| Exploratory testing | agent over MCP + recording findings as scenarios | medium, main LLM value |
| Design conformance | design source over MCP + visual comparison | medium |
| Bug report: steps, video, logs, severity, ticket | agent; steps come from the scenario and evidence | high |
| Re-test a fix and adjacent regression | `/bugfix` + bug scenario in regression | high |
| Flaky vs real failure | re-runs + analysis | medium, needs rules |
| "Inconvenient, ugly, confusing" | vision model gives a signal only | low |

Outside the 95–99%: real hardware specifics (vendors, camera, NFC, biometrics, Bluetooth), real
payments and carrier SMS (partly covered by sandboxes and debug-build back doors, later a device
farm), product/UX judgement (the agent flags, a human decides).

The core difficulty is the **oracle**, not the run: knowing what is correct. Replacement rests on
three things:

1. Oracle: the `v1rus-workflow` source of truth extended to system level (requirements/AC, design,
   behaviour baseline).
2. Testbed: as defined above.
3. Accumulation: every finding becomes a deterministic scenario; the LLM is spent only on new work
   and exploration, so regression gets cheaper over time.

## 6. Layering sketch

| Layer | Responsibility |
|---|---|
| core | testbed contract, template/instance lifecycle, provisioning ladder, evidence format, verdict, place in the workflow |
| node, dotnet, go | services: Testcontainers, compose, in-process hosts |
| react | browser: Playwright with traces and video |
| android, kmp | devices through the device driver contract |
| fullstack | several services and clients in one testbed |

## 7. Open questions

1. How a template is described: own format, an existing one (compose, devcontainer) or a mix.
2. How a check is written: natural-language steps for the agent or executable scripts.
3. Evidence and verdict: what is collected (`.claude/tasks/<slug>/evidence/`?) and when a check passes.
4. Place in the workflow: an L3 pyramid level, by task type, a separate command, or several.
5. Multi-actor coordination: inside the device driver, or v1rus coordinating one driver instance per
   role.
6. Remote testbeds (k8s, cloud preview environments, shared dev testbed): in scope, and how the one-time
   confirmation works.
7. Which kinds of complex checks are in scope: end-to-end by AC, load and performance, chaos
   (dependency failure), migrations on a data copy.
8. Which stack to prototype first.
