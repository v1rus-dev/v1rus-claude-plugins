# acceptance.json

`.claude/tasks/<slug>/acceptance.json`, made by `v1rus-accept init` from the criteria (`- **AC-1** — …`). You fill in `checks`.
Criterion texts stay in the requirements; the two sets of ids must be equal.

```json
{
  "schema": "v1rus.acceptance/v1", "slug": "login-double-tap", "version": 1, "kind": "bugfix", "flow": "light",
  "language": "ru", "base": "<set by init>",
  "criteria": [
    {"id": "AC-1", "checks": [{
      "type": "command", "run": "<project command that runs this test>",
      "proves": "two taps during a request send one request",
      "fails_if": "the button stays active while the request runs",
      "expect": {"tests": {"report": "**/test-results/**/*.xml", "min": 1}},
      "red": {"mode": "base", "overlay": ["<regression test file>"], "match": "expected 1 but was 2"}
    }]},
    {"id": "AC-2", "checks": [{"type": "screenshot", "screen": "login", "states": ["loading", "error"], "compare": ["before"],
      "labels": {"loading": "<name for the reader>"}, "proves": "the button shows progress", "fails_if": "it looks active"}]},
    {"id": "AC-3", "checks": [{"type": "manual", "ask": "Sign in with a fingerprint on a phone", "why": "an emulator cannot do it"}]}
  ],
  "amendments": []
}
```

`proves`, `fails_if`, `ask` and `why` are read by the developer: the task's language, one sentence, about behaviour.

| Type | Decided by | Rules |
|---|---|---|
| `command` | the script | `run` with bash at the project root; `expect` is one of `{"output": "<regex>"}` and `{"tests": {"report": "<JUnit XML glob>", "min": n}}` |
| `screenshot` | the developer | every criterion that changes a screen. `compare`: `["before"]` for an existing screen, `["design"]` with `"reference": "<picture in the repo>"` (or one per state), both, or `[]` for a new screen without a design |
| `evidence` | the developer | video, log, measurement: a file you attach after the last code commit: `v1rus-accept attach <slug> AC-2 <file> --note "…"` |
| `manual` | the developer | only when no command and no picture can show it; `ask` and `why` |
| `pending` | — | missions only, names the `milestone` that fills it |

- **A check must fail when the behaviour is missing.** A build, a linter or a text search proves none. Name the narrowest
  command that shows the behaviour, not the whole suite. In a mission only a criterion about the whole suite itself runs it, with exactly the command of `suite` or
  `slow` in `mission.json` (put a JUnit report option there, not here) and the same `expect` in every such check: one run serves them all and the runner.
- `output`: a Python `re.search` over stdout and stderr together, case-sensitive, `.` stops at a line end; the exit code must be 0 as well.
  `match` of `red`: the same, or the literal text. A text that also appears when nothing ran ("OK" of an empty suite) proves nothing: match the count or the value.
- A command that ends in `|| true`, `; true`, `; exit 0` or `; echo …`, background commands and commands the guards refuse are rejected; so is one
  with the project's absolute path or a path in `.claude/tasks` or `.claude/reports`, because it would not test the clean copy.
- `tests`: reports matching the glob are deleted before the run, so an old one cannot pass. Zero tests is an error.
- **Below complexity 7 no permanent test is needed.** Put a disposable check into
  `<main checkout>/.claude/reports/<slug>/disposable/<path in the project>` and list the path in `"disposable": ["…"]`. The script lays it
  over the clean copy. It cannot replace a tracked file.
- **Red proof** (`red`, at least one in a `bugfix`): the same check without the fix must fail with output matching `match`, a regular expression.
  `{"mode": "base", "overlay": ["<test file>"]}` runs it on the commit where the task started, with these files from the new commit.
  `{"mode": "revert", "restore": ["<fixed file>"]}` takes the new commit and restores the fixed files from the base, for a test that
  needs new API; `"patch": "<file in the task folder>"` instead of `restore` when fix and API share a file. Not known before the
  test exists: `{"mode": "pending"}`, filled by an amendment with the reason `planned`.
- `"obstacle": "<what prevents it, what was tried>"` on a check: something outside the task makes it impossible here. It counts only
  when the acceptor confirms it, and the result then waits for the developer.
- **Pictures.** With a `capture` command in the settings the script takes them itself, on the base and on the commit: the command gets
  `V1RUS_SCREEN`, `V1RUS_STATE` and `V1RUS_OUT` (the PNG to write) and must give the same picture every time (size, theme, locale, data, no animation).
  Without one you take them: "before" at stage 3, "after" once the code is committed: `attach <slug> AC-2 shot.png --side before|after --state loading --note "…"`.
  With `["before"]` both pictures are required, so a state the base does not have goes into a check of its own with `"compare": []`.
  List only states that change: an equal pair counts as "the screen did not change". "This screen must not change" is a `command` (the project's screenshot tests).
- `"gate": false` on `screenshot` or `evidence` makes it an illustration next to another check.
- `"milestone": "M2"`: due by that milestone; the runner executes it there. Without one it is due at the end.

## Project settings: `.claude/acceptance.config.json` (all optional)

```json
{"setup": "<prepare a fresh copy>", "copy": ["local.properties"], "capture": "<writes one PNG to $V1RUS_OUT>", "workspace": "clean", "timeout_min": 30,
 "tests": {"globs": [], "skip_markers": []}, "nearby": {"obvious": 5, "explore": 5}, "look": true, "done_gate": true, "understood": true}
```

`run` works in a new worktree of the commit, so ignored files are absent there: `copy` names those the build needs (never keys or
keystores), `setup` installs what is not in git. `"workspace": "in-place"` only where a second checkout cannot build. Propose missing values in the
opening interview; never invent a command. `setup`, `copy` and `capture` that came with
someone else's commit need the developer's one-time `v1rus-accept approve <slug>`; adapters always do. In place there is no old state of the code: a before
picture or a red proof by `base` becomes `unverified` and is left for the developer.

## Limits worth knowing

- The text of a criterion belongs to the version: another wording needs a higher `version` and an amendment, like another check. `base` and `kind` never change.
- An equal picture for two states, the design attached as the result, and a picture of one plain colour prove nothing.
- A result belongs to the exact code, contract and disposable files. Any product commit needs a new `run` and a new judgement; changes in the task folder do not.
- A check that failed and then passed on the same code is flaky and not proved. Make it stable, by a commit or an amendment of the command. A
  service or device that was down is the usual cause: check that it answers inside the command, before the test.
- Every existing test whose lines were changed or removed is shown to the acceptor and in the report; added tests are not.
- "Before" pictures belong to the base, all other attachments to the current code.
