# Agent Prompt Templates

Reference for `write-tests` Phase 4.2 — see `../SKILL.md` for the skill entry point.

Pick the template that matches the agent you selected in Phase 4.1 and fill in the `{…}`
placeholders from Phases 1-3. Keep the section headings exactly as written so downstream
agents can locate the slots reliably.

Every delegation prompt must include:

1. **Target code paths** — full file paths to the code being tested
2. **Test Infrastructure Summary** — from Phase 2
3. **Test cases to implement** — from Phase 3 plan
4. **Existing test examples** — path to 1-2 representative test files for style reference.
   If no existing tests exist (scaffolding from scratch), set the slot to:
   `"No example available — infer conventions from build config and project naming."`
5. **Test plan** — if one was found in Phase 1.5, include its path
6. **Regression scenario** — in Regression Mode only: the structured bug description from
   Phase 1.1 (`regression-scenario` input). Omit or set to "N/A" in normal mode.

## Prompt template for `v1rus-core:test-writer`

```
Write unit tests for the following code. Match the project's existing test conventions exactly.
Load these skills first: {skills from Phase 4.1}

## Target code
Read these files:
{list of file paths}

## Test Infrastructure
{Test Infrastructure Summary from Phase 2}

## Regression scenario (Regression Mode only — omit or "N/A" otherwise)
{regression_scenario: root cause + reproduction steps + expected vs actual behavior}

## Test cases to write
{list of test cases from Phase 3}

## Style reference
Read this existing test for style and conventions: {path to example test}

## Test plan (optional)
{path to test plan from docs/testplans/, or "No test plan available"}

## Requirements
- Write complete, compilable test files — no TODOs, no placeholders
- Follow the project's existing naming, assertion, setup and test-double conventions exactly;
  do not introduce a new mocking library
- Write the cases of the test case list and no others; compile them, do not run them
- Place test files in the correct test source set / test target and package
- Each test function tests exactly one behavior; names describe behavior, not implementation
- {language requirements below}
- IF Regression Mode (regression scenario is set): write EXACTLY ONE test for the
  regression scenario above — do NOT sweep for other coverage gaps; add a one-line
  comment on the test function: `// Regression: verifies fix for [root cause]`

Respond in the same language as the user's request.
```

### Language requirements

- **Kotlin** — same mocking approach as existing tests (fakes, MockK or Mockito-Kotlin, whichever
  the project uses); coroutine code via the project's test dispatcher / `runTest`.
- **Swift** — follow the project's framework (Swift Testing `@Test` / `@Suite` vs XCTest
  `XCTestCase`), never mixing the two in one file; protocol-backed fakes, stubs, spies; async code
  via `async` tests and structured concurrency, no `DispatchSemaphore` hacks.
