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
| 3 | `ACCEPT freeze <slug>`, commit with the plan; "before" pictures no command can take later: `attach --side before` | you | yes | yes | after 4 |
| 4 | acceptor `contract` | acceptor | — | beside the coding | before 3 |
| 5 | Code, self-check, commit | as always | yes | yes | steps |
| 6 | Quality gate, and in the same message as its first reviewer the acceptors `ACCEPT searches <slug>` names (`nearby`, `explore`); then the fixes of both, commit | reviewers, acceptors | yes | yes | final session |
| 7 | `ACCEPT searches <slug>` again (starts nothing after a small fix), `ACCEPT run <slug>`, `ACCEPT run <slug> --nearby` | script | yes | yes | milestones and final |
| 8 | judgement | acceptor | `full` | `final` | `final` |
| 9 | `narrative.json` (optional), `ACCEPT report <slug>`, `ACCEPT finish <slug>`, commit the task folder, push | you | yes | yes | the runner |

- **Side by side, never in a row.** Agents that do not wait for each other start in one message: the `contract` acceptor with the `implementer`
  (you write the code yourself → start it in the background), the searches with the reviewers. Touch no file while a search runs: it records only
  against the commit it looked at. Leave `acceptance.json` alone until the `contract` answer is there.
- **The contract is reviewed at most twice.** Refused checks: take the acceptor's `better`, one amendment for all of them, commit, one more
  `contract` call (it looks only at what changed). Refused again → amend once more and go on: `final` decides about the check with the result.
  A wish without a criterion (`missing`) needs one; in a mission, where nobody can answer, a wish still
  uncovered after the second review does not stop the work and stands in the report.
- **`explore` goes by risk.** `searches` decides from the diff, not you: always for the full flow and a mission; in the light flow when the change is
  over 60 lines or 3 files, touches a build file or a risky word (login, money, storage, …), or when the `nearby` acceptor asks for it. The report says when nobody searched.
- The task is finished only when `finish` says so. Push is never blocked by acceptance: an unfinished branch may be
  pushed, and its status says "not finished".
- **Not accepted** (exit 1 or 2 of `run`, `finish` or the acceptor's refusal) → back to the author with the reasons, one `reviewer`
  pass over the fix, then stages 7 to 9 again. **Searches run once.** After a small fix (up to 150 changed lines in all) the
  script keeps their scenarios and only runs them again; it says so when a new search is needed. **After two failed rounds** stop: `ACCEPT report <slug> --blocked "<reason>"
  --tried "<what>" --question "<one question>"`, commit, push, tell the developer.
- Fix what a scenario shows this change broke. A rare case the change did not break and no criterion names goes to the report as a follow-up, not into the code.
- A wrong check is corrected, not bypassed: raise `version`, add `{"version": 2, "criterion": "AC-1", "reason": "…"}` to `amendments`, commit,
  acceptor `contract` (light flow: the next `full` covers it; full flow: the rule of two reviews above). Filling a `pending` check or red proof has the reason `planned`.
  The report shows the first and the current form.
- Files the developer had unfinished before `init` are remembered and do not count. Files not added to git stop nothing, but the report names them.
- The work had to begin before the contract (a T0 that grew): `freeze --late "<reason>"`; the acceptor's `contract` review is then
  needed in the light flow too, any time before `finish`.
- `freeze` names what the developer still has to allow; when it names nothing, everything is allowed. `run` says `approve` is needed → the commands come from settings, or from someone else's files. Show them to the developer
  and let them allow it. Never work around it.

## Medium changes

Work in the main session without a pipeline. How big it is you do not decide: a Stop hook measures what this session changed (from 25 product lines,
more than 3 files, or 5 lines around login, money, storage, …; tests, docs and lock files do not count). Small → your short report is enough. Medium →
one independent look, about a minute, no contract and no pages:

1. The change is ready and self-checked. `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/v1rus-look" measure` says medium (or the hook did) → start a new
   `v1rus-core:acceptor`, wait for it and touch no file meanwhile. The prompt, nothing added:
   > Mode: `look`. LOOK: `python3 "<plugin root>/scripts/v1rus-look" --project "<absolute path>" --session "<$CLAUDE_CODE_SESSION_ID>"`.
   > Follow your instructions for this mode. Your answer to me is at most five lines.
2. Fix what it found. A fix up to 20 lines (a tenth of a big change, at most 100) needs no second look; a bigger one gets one more, never a third.
3. Close with the short report, opened by «Сделано всё.», or by «Не сделано из взятого:» with the table «Что | Почему» (what of your line «Беру в работу» is missing and why), and one line in it: what the independent check tried, what it found, what nobody checked.

In delegated work a hook refuses the completion report (`worker_done`) of a medium change without a fitting look, in every repository the session
worked in. A `v1rus-core:reviewer` counts as a look too, and several add up: no more than that many changed lines may be left that none of them opened or that changed since. A hook notes the
code at its start, the rest is read from its own log, so there is nothing to record. `expert-reviewer` does not count: through one lens it cannot say that the change does what was
asked. A task with a contract counts only once `finish` accepted it. If nobody could look, the report says so in a line of its own: «Независимой проверки не
было: <почему>»; for a task on its way: «Приёмка не пройдена: <почему>», or «Задание не закончено» in the subject.
`"done_gate": false` turns only this off.

Nothing is committed for it. A task that grows (several criteria, a migration, a new screen flow) belongs in `/feature`: say so.
`"look": false` in `.claude/acceptance.config.json` turns it off for a project.

## Tests in the contract

A check names the narrowest test of its criterion; the whole suite belongs to the end of a milestone and of the task (*When tests run*, `v1rus-workflow`
skill). In a mission the runner runs it: `validate` and `freeze` refuse a check that runs it again in another form. A criterion about the whole suite itself has exactly the
command of `suite` or `slow` in `mission.json`; that run then counts for the runner, for every check with the same command and for a later `run` on the same code,
and `slow` waits for the end of the mission. No criterion is dropped for it.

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

A task with a `- Promise:` line in `STATE.md` (one line, what you took on) opens its report with what the acceptor found missing against it.
`"promise": false` in `.claude/acceptance.config.json` or `V1RUS_PROMISE=0` turns the line off everywhere.

The final message is at most six lines: «Сделано всё.» or what is not done and why (that table does not count as lines), headline, verdict, what is needed from the developer, the full path of `REPORT.html`.
