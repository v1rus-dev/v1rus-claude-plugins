---
name: acceptance
description: |-
  Acceptance without trusting the author: the contract of checks (acceptance.json), v1rus-accept, the acceptor agent, what broke nearby, the report, `finish`. Load when a /feature, /bugfix or mission reaches the contract or acceptance stage, or to explain a result.
---

# Acceptance

An agent's statement that its work is done is not evidence. Two barriers, both required: a **script** proves
that a check really ran against the committed code; an independent **acceptor** judges whether the check proves the
criterion. This catches overconfidence, shortcuts and forgetting, not deliberate forgery: the agent, the script and the evidence share one user.

`ACCEPT` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/v1rus-accept" --project "<absolute path of the project>"`. Exit codes: 0 PASS, 1 FAIL, 2 ERROR, 3 PARTIAL (finished,
waits for the developer), 4 INVALID (contract, settings, approval or arguments). Schema and examples:
[`references/contract.md`](references/contract.md) — read it before writing a contract; with the script's own messages it is complete, so do not
read the script. Connecting a tracker, a viewer or a
device tool: [`references/adapters.md`](references/adapters.md); without them everything works.

## Flows

**Light**: T1, and a `/bugfix` with complexity up to 6 and no risk flag. **Full**: T2 and any other `/bugfix`. **Mission**: T3.

| # | Stage | Who | Light | Full | Mission |
|---|---|---|---|---|---|
| 1 | `request.md`: the developer's words and interview answers. Criteria in `requirements.md` / `debug.md`. `ACCEPT init <slug> --kind … --flow … --language …` | you | yes | yes | yes |
| 2 | Write the checks into `acceptance.json` | planner (light: you) | yes | yes | yes, later milestones `pending` |
| 3 | acceptor `contract` | acceptor | — | yes | yes |
| 4 | `ACCEPT freeze <slug>`, commit with the plan; "before" pictures no command can take later: `attach --side before` | you | yes | yes | yes |
| 5 | Code, self-check, quality gate, commit | as always | yes | yes | steps |
| 6 | `ACCEPT run <slug>` | script | yes | yes | milestones and final |
| 7 | what broke nearby | acceptor | `full` + `explore` in parallel | `nearby` + `explore` in parallel, then `ACCEPT run <slug> --nearby` | final session, as full |
| 8 | judgement | acceptor | the same `full` call | `final` | `final` |
| 9 | `narrative.json` (optional), `ACCEPT report <slug>`, `ACCEPT finish <slug>`, commit the task folder, push | you | yes | yes | the runner |

- The task is finished only when `finish` says so. Push is never blocked by acceptance: an unfinished branch may be
  pushed, and its status says "not finished".
- **Not accepted** (exit 1 or 2 of `run`, `finish` or the acceptor's refusal) → back to the author with the reasons, one `reviewer`
  pass over the fix, then stages 6, 8 and 9 again, with `run --nearby` before 8. **Searches run once.** After a small fix (up to 150 changed lines in all) the
  script keeps their scenarios and only runs them again; it says so when a new search is needed. **After two failed rounds** stop: `ACCEPT report <slug> --blocked "<reason>"
  --tried "<what>" --question "<one question>"`, commit, push, tell the developer.
- Fix what a scenario shows this change broke. A rare case the change did not break and no criterion names goes to the report as a follow-up, not into the code.
- A wrong check is corrected, not bypassed: raise `version`, add `{"version": 2, "criterion": "AC-1", "reason": "…"}` to `amendments`, commit,
  acceptor `contract` (light flow: the next `full` covers it). Filling a `pending` check or red proof has the reason `planned`.
  The report shows the first and the current form.
- Files the developer had unfinished before `init` are remembered and do not count. Files not added to git stop nothing, but the report names them.
- The work had to begin before the contract (a T0 that grew): `freeze --late "<reason>"`; the acceptor's `contract` review is then
  needed in the light flow too.
- `freeze` names what the developer still has to allow; when it names nothing, everything is allowed. `run` says `approve` is needed → the commands come from settings, or from someone else's files. Show them to the developer
  and let them allow it. Never work around it.

## Starting the acceptor

Always a new `v1rus-core:acceptor`, never a continued one, never you in its place: if the agent cannot run, the task is blocked. The
prompt is fixed; fill in the brackets and **add nothing**, no summary of the work, no opinion, no hint:

> Slug: `<slug>`. Mode: `<mode>`. ACCEPT: `python3 "<plugin root>/scripts/v1rus-accept" --project "<absolute path of the project>"`.
> Follow your instructions for this mode. Your answer to me is at most five lines.

Only the acceptor may call `record`; a hook refuses it from anyone else.

## What waits for a person

`manual`, `screenshot` and `evidence` checks never stop the work. They are listed in the report as "waiting for you", a mission included. The
developer answers in chat in plain words; you record it: `ACCEPT answer <slug> AC-3.1 ok|wrong|accept-risk --note "<their words>"`. The harness
asks them to confirm. Never answer on your own. `wrong` is new work.

## The author's part of the report

`narrative.json`: `{"how": ["…"], "technical": ["…"]}`, short sentences in the task's language, shown as "from the author". Verdicts, counts, test
changes, `ASSUMPTION:` and `DECISION:` lines come from the script, headline and summary from the acceptor. Never write or edit a report by hand.

`report` writes three things: `REPORT.html` in the report home (the page to read, with pictures), `TESTER.html` there when the acceptor
gave tester steps (one file to send to a tester; the developer sends it), and `REPORT.md` in the task folder for git.

The final message is at most six lines: headline, verdict, what is needed from the developer, the full path of `REPORT.html`.
