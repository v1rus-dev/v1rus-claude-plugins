---
name: write-tests
description: |-
  Writes tests for existing code that lacks coverage, or a focused regression test for a bug fix: discovers the test infrastructure, plans cases, delegates to implementer, verifies they pass. Use for "write tests for", "increase coverage", "add a regression test". Not for test-plan documents.
---

# Write Tests

Orchestrate retroactive test generation for existing code that lacks coverage. The skill
discovers what needs testing, understands the project's test infrastructure, plans test cases,
delegates code generation to the appropriate agent, verifies the tests, and reports results.

**Key principle:** this skill is an orchestrator. It never writes test code directly — it
delegates to the `v1rus-core:test-writer` agent, which loads the stack's convention skills
(Kotlin or Swift). UI targets (Compose / SwiftUI) are out of
scope — no device/UI tests. The skill's job is discovery, planning, delegation, and verification.

**What deserves a test** is defined once, in the `v1rus-workflow` skill (*Which tests are worth writing*): critical behaviour and found bugs, no duplicates, nothing for
simple code, also when the request says "increase coverage" (say what you left out and why). An explicit list from the developer wins.

**Author-fixes-broken-tests rule** — see the `v1rus-workflow` skill, *author fixes broken tests*. Skipping or `@Ignore`-ing without a tracked follow-up issue is not allowed.

**Disambiguation:**
- *Intentional behaviour change* — your new test asserts a different (intentional) outcome from a pre-existing test → update the older test in the same run, with a one-line comment explaining the new contract.
- *Unintentional break* — a previously green test fails after your change and the change shouldn't have affected that behaviour → the change is wrong; revise it.
- *Pre-existing failure on main* — a test was already red before this run → out of scope; report it and continue.

---

## Phase 1: Scope Target

### 1.1 Accept target

Target may be a file path, class/type name, module or directory, or a vague reference ("the auth module"). Resolve vague references via a code-index tool when available; fall back to `Grep` / `Glob` + `Read`. If still ambiguous, ask **one clarifying question** before proceeding.

**Regression Mode:** the caller may pass a `regression-scenario` — root cause, reproduction steps, expected vs actual behaviour (typically from `.claude/tasks/<slug>/debug.md`). When present, the skill skips the broad coverage sweep (1.4), uses the scenario as the sole test case (3.1), and skips prioritization (3.2). Output is one focused test that fails on the original buggy code and passes with the fix.

### 1.1.1 Generate slug

Short kebab-case slug from the target name (e.g. `user-repository`, `auth-module`). Used in `.claude/tasks/<slug>/test-findings.md`.

### 1.2 Read target code

For each file in scope identify: public API surface, dependencies (constructor params, injected services), complexity indicators (branching, state, error handling), and whether the code is UI (Compose / SwiftUI — **out of scope**, no device tests written) or non-UI (business logic / data layer / services / models / repositories — the testable surface).

### 1.3 Find existing tests

Check standard test locations — Kotlin: `src/test/`, `src/androidTest/`, `src/commonTest/`; Swift: `Tests/<TargetName>Tests/` (SwiftPM) or the Xcode test target. Prefer a code-index tool to locate test classes by symbol; fall back to `Grep`. Look for `@Test` (JUnit / Swift Testing) or `XCTestCase` subclasses that exercise the target.

### 1.4 Identify untested code

**Skip in Regression Mode.** List the critical behaviour of the target, then look for a test at any level that already proves it (a caller's test counts): none → a gap; some
harmful failure missing → a gap for that case only; proved → skip. Simple code is not a gap.

### 1.5 Check for existing test plan

Look for a test plan in `docs/testplans/` covering the target. If found, read it and feed its test cases into Phase 3. If not found, proceed without one — a test plan is helpful but not required.

---

## Phase 2: Discover Test Infrastructure

Testing infra detection — see the `v1rus-workflow` skill, *test infrastructure*, for project-marker files. Inspect 3-5 existing test files plus the relevant build configuration to discover the framework, assertion library, mocking / test-double approach, async-testing helpers, and naming / file-placement conventions. Compile results into a structured **Test Infrastructure Summary** that the Phase 4 `test-writer` consumes verbatim.

The goal is simple: generated tests must look hand-written. Never introduce a new framework or style that isn't already present in the project.

See [`references/test-infrastructure-discovery.md`](references/test-infrastructure-discovery.md) for the detection tables (frameworks, assertions, mocking, async, UI, DI, naming, placement, setup, assertion style) and the exact Test Infrastructure Summary template.

### Framework detection

Engineer agents follow the canonical algorithm from [`references/test-infrastructure-discovery.md`](references/test-infrastructure-discovery.md): existing test files in the module under change → build-file dependencies → match the project's existing framework → platform default (Android/Kotlin JVM: JUnit 5 + MockK; KMP: `kotlin.test`; iOS ≥ 5.9: `swift-testing`; iOS < 5.9: XCTest). Stop at the first step that yields a definite answer; never introduce a new framework without explicit user approval. UI / instrumentation test frameworks are out of scope.

Other ecosystems (Java-only, JS/TS, Rust, etc.) are out of scope for `write-tests` delegation in this plugin; surface them to the user.

#### Escalation rules

- **More than one framework in existing tests** → `test-writer` picks by majority of files in the affected module; if the split is even, asks one clarifying question before generating.
- **Detected framework is unavailable in the toolchain** (e.g. `swift-testing` on toolchain < 5.9) → fall back to the older platform default; record the fallback in the Test Infrastructure Summary and in a header comment of the generated test.
- **Required framework dependency is missing entirely** → `test-writer` stops and asks the user before adding the dependency. `write-tests` does not auto-add dependencies.

---

## Phase 3: Plan Test Cases

### 3.1 Generate test cases

**Regression Mode:** use the `regression-scenario` as the single test case. Derive:
- **What to test:** the exact reproduction scenario — no broader sweep
- **Test type:** unit (preferred); integration only if the reproduction requires real
  collaborators (e.g., database + service interaction)
- **Dependencies to mock/fake:** only those required for the specific scenario
- **Pass/fail contract:** the test must fail on the original buggy code and pass with
  the fix applied; document this expectation as a comment in the test body

**Normal Mode:**

For each gap in critical behaviour, determine:

- **What to test:** the behaviour, and the failures that can really happen and would do harm
- **Test type:** unit (isolated, mocked dependencies) or integration (real collaborators)
- **Dependencies to mock/fake:** which collaborators need test doubles
- **Input scenarios:** the fewest that prove it

### 3.2 Prioritize

**Skip this phase in Regression Mode** — a regression scenario is always a single focused test case; no prioritization is needed.

Priorities — see the `v1rus-workflow` skill, *Which tests are worth writing*. If the target is large (more than 5 classes to test), present the list with a one-line note on each (complexity, risk surface) and ask the user which to prioritize; recommend starting with the highest-complexity / highest-risk subset. If the target is small (5 or fewer classes), proceed without asking.

### 3.3 Lightweight plan

Create an internal (not saved to file) plan listing:
- Target class/function
- Test cases with one-line descriptions
- Dependencies to mock/fake
- Any special setup needed (coroutine dispatcher, test database, etc.)

---

## Phase 4: Generate Tests

Delegate test code generation to the appropriate agent. The skill provides all context;
the agent writes the code.

### 4.1 Select skills

The agent is always `v1rus-core:test-writer` (it never changes production code). Name the
convention skills it must load, by target language:

| Target code type | Skills to load |
|-----------------|-------|
| Kotlin business logic, data layer, domain, ViewModel | `v1rus-kotlin:kotlin-conventions`, `v1rus-kotlin:kotlin-coroutines`, plus the stack's testing skill (`v1rus-kmp:kmp-testing` or `v1rus-android:android-testing`) |
| Swift business logic, data layer, services, models, repositories | `v1rus-kmp:swift-conventions` |

**UI targets (Compose / SwiftUI) are out of scope** — no device/UI tests are written; note them
and skip. If a named skill is not installed, say so and continue with the project's own tests as
the style reference.

### 4.2 Agent prompt

Every delegation prompt must include: target code paths, the Phase 2 Test Infrastructure
Summary, the Phase 3 test cases, a style-reference test file, and the Phase 1.5 test plan
if one exists.

See [`references/agent-prompts.md`](references/agent-prompts.md) for the prompt template and the
per-language requirements. Fill in the `{…}` placeholders and keep the section headings intact.

---

## Phase 5: Verify

### 5.0 Regression Mode: verify pass/fail contract

**Regression Mode only — skip in Normal Mode.**

A regression test written after the fix is green "by construction" and may assert something
that would have been green even before the fix. Before running it with the fix, verify
the contract: the test MUST fail on the original buggy code.

Steps:
1. **Identify fix commits.** Primary source: `git log origin/main..HEAD --pretty=format:"%H" -- <fixed-files>`
   on the branch — that is the authoritative list of fix commits for the affected files. If the
   caller passed a hint (e.g. an `<slug>-debug.md` with a "Commit"/"Commits" field, or commit
   hashes provided in chat), use it to narrow the set; otherwise use the full git-log output.
   If a single hash → use it directly. If multiple hashes → collect all of them; revert in
   reverse order (newest first).
2. **Take the fix out in a separate worktree.** The developer's working tree is never reset, reverted
   or cleaned: it may hold work that is not committed. Only the new test is copied over:
   ```bash
   wt=$(mktemp -d)/red
   git worktree add --detach "$wt" HEAD
   cp --parents <new-test-file> "$wt"/        # from the repository root; no --parents on macOS: mkdir -p, then cp
   git -C "$wt" revert --no-commit <hash-N> ... <hash-1>   # newest first; a merge commit alone, with -m 1
   ```
   A merge commit is one for which `git show --no-patch --format="%P" <hash>` prints two hashes. A fix that is
   not committed yet needs no revert: `HEAD` is already the code without it.
3. Run **only the new regression test** there (use the narrowest filter available):
   ```bash
   # Kotlin: run a single test class
   (cd "$wt" && ./gradlew :module:test --tests "*.ClassName")
   # Swift: run a single test
   (cd "$wt" && swift test --filter Suite/testMethod)
   ```
   Untracked local files the build needs (an SDK path, say) are missing there; name the missing one in the
   receipt when the build cannot start, and do not count that as RED.
4. **Remove that worktree, and only it**, whatever the result: `git worktree remove --force "$wt"`.
5. **If RED** (the test's own assertion fails; a compile error is not RED) → contract verified. Record it in the
   write-tests receipt (`.claude/tasks/<slug>/write-tests.md`, append one line):
   `Regression contract: VERIFIED — test RED on revert of fix commits (<hash-1>…<hash-N>), GREEN with fix.`
   Proceed to Phase 5.1.
6. **If GREEN on buggy code** → the test does NOT capture the regression. It is structurally wrong and should not
   be salvaged; the next implementation pass needs a different approach. Delete the test this run created, by
   name; in a file that existed before, take out only the added test.
   Before returning to the caller, produce a Coverage Diagnosis (see Phase 6.5) that explains:
   - What the test asserts and why that assertion passes even without the fix
   - What aspect of the bug the test missed (wrong entry point, wrong layer, assertion
     on a side effect rather than the cause, etc.)
   - What would need to change for the test to actually catch the regression
   Report this to the caller as an **Ineffective Test** (not a Production Bug — see Phase 6.5
   status `INEFFECTIVE`), attaching the Coverage Diagnosis so the next implementation pass
   has a concrete direction for addressing the test design, not just the fix.
   Do NOT continue to Phase 5.1.

**Conflict handling:** if `git revert` conflicts, take the buggy side in the worktree
(`git -C "$wt" checkout --theirs <file>`), then run step 3. Do NOT resolve toward the fix side: that would
produce a false GREEN.

### 5.1 Run tests

Run the new tests once, by filter (Regression Mode: with the tests of the fixed code), using the build system already in the project — Gradle (`./gradlew :module:test`), SwiftPM (`swift test`, optionally `--filter <Suite>/<method>`), or Xcode (`xcodebuild test -scheme <Scheme> -destination 'platform=macOS' -only-testing:<TestTarget>/<TestClass>/<testMethod>`). No-device unit / integration tests only — instrumented / Compose UI / device tests are out of scope.

### 5.2 Handle failures

If tests fail, classify each failure:

| Failure type | Action |
|-------------|--------|
| **Test bug** — incorrect assertion, wrong setup, missing mock | Fix via `test-writer` (max 3 attempts) |
| **Production bug** — test correctly exposes a real bug in the target code | Do NOT fix. Record as a finding. |

**How to distinguish:**
- Read the stack trace and the failing assertion
- If the test expectation contradicts the actual code behavior and the code behavior
  looks intentional → test bug (fix the test)
- If the test expectation matches the documented/expected contract but the code violates
  it → production bug (report it)
- If unclear → err on the side of reporting as a finding rather than silently fixing

### 5.3 Fix cycle

For test bugs:
1. Delegate the fix to `test-writer` with the failure output and the test file path
2. Re-run only what failed
3. Repeat up to 3 times total

If tests still fail after 3 attempts — produce a Coverage Diagnosis (see Phase 6.5)
that summarises what was attempted in each round and what the specific technical obstacle is.
Stop and include the diagnosis in the final report.

### 5.4 Commit and push (Regression Mode only)

**Regression Mode only — skip in Normal Mode.**

After all tests pass (Phase 5.1 green), commit the generated test file(s) and push to the
current branch. Normal Mode leaves file management to the user; Regression Mode commits and
pushes so the test lands on the PR branch automatically as part of the bugfix work.

```bash
git add <test-file-paths>
git commit -m "Add regression test: <scenario — subject line ≤72 chars total>"
git push
```

The commit message should name the bug scenario, not just say "add test" — it becomes part
of the permanent history explaining why this test exists.

---

## Phase 6: Report

Present a concise report covering:

- **6.1 Files created** — list of new test files with their paths and per-file test counts.
- **6.2 Coverage summary** — what is now tested that wasn't before; for partial coverage, list what was skipped and why.
- **6.3 Test results** — pass/fail counts; for failures after 3 fix attempts, name each failing test with a one-line reason.
- **6.4 Findings (production bugs)** — list real bugs the tests exposed (do NOT fix). Save to `.claude/tasks/<slug>/test-findings.md` only when production bugs are discovered. Schema:

```markdown
# Test Findings: {target description}

Date: {YYYY-MM-DD}
Target: {file/module path}

## Production Bugs Found

### 1. {short description}
- **Location:** {file:line}
- **Issue:** {what the code does wrong}
- **Expected:** {correct behavior}
- **Test:** {file:testName that exposed it}
- **Severity:** Critical / Major / Minor
```

### 6.5 Coverage Diagnosis (Regression Mode — when test could not be completed)

**Regression Mode only.** Produce this section when the regression test failed for any
reason: ineffective test (GREEN on buggy code in Phase 5.0), tests still failing after
3 fix attempts (Phase 5.3), or test could not be written at all.

The diagnosis must answer three questions concisely:
1. **What was tried** — what assertion / test approach was used
2. **What blocked it** — the specific technical obstacle (not just "test failed"); e.g.:
   - "The assertion targets the return value, but the bug is in a side effect on a
     non-injectable static field"
   - "The reproduction requires two threads interleaving; TestCoroutineDispatcher
     serialises all work on one thread, preventing the race"
   - "The affected code path is guarded by a native method with no test double"
3. **What would make it testable** — what change to the code or test setup would
   allow a reliable regression test in the future

Save to `.claude/tasks/<slug>/regression-coverage.md`:

```markdown
# Regression Coverage Diagnosis: {bug slug}

Date: {YYYY-MM-DD}
Status: INEFFECTIVE | FAILED | NOT_ATTEMPTED

## What was tried
{test approach and assertion used, or why no test was written}

## Technical obstacle
{specific reason — concrete, not generic}

## To make testable
{what would need to change in code or test setup}
```

Reference this file in the PR body.

---

## Constraints

- **Test plans are optional input** — this skill consumes test plans from
  `generate-test-plan` when they exist, but works independently without one.
- **No task-folder artifact for tests** — the test files themselves are the artifact.
  Only create `.claude/tasks/<slug>/test-findings.md` if production bugs are found.
