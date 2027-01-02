# v1rus-core

Corporate engineering baseline for v1rus. Stack-agnostic: every v1rus project installs this
layer, directly or as a dependency of `v1rus-kotlin` / `v1rus-compose` / `v1rus-kmp` /
`v1rus-android` / `v1rus-flutter`.

```
/plugin install v1rus-core@v1rus-dev
```

## What it contains

| Component | What it does |
|---|---|
| `hooks/charter.md` + `inject-charter.py` | The engineering charter (~2.5 KB), injected at every session start — hard rules not covered by hooks, communication (work is estimated by size, never in time), principles, the gates in one line, which agent to use for what. This is the plugin's replacement for a shared `CLAUDE.md`. |
| `hooks/git-guard.py` | Blocks the shell-shaped non-negotiables: `sudo`, git-hook bypass (`--no-verify`), plain `--force` push, and commit/push from `main` / `master` / `develop`. |
| `hooks/secrets-guard.py` | Programmatic backstop over secret files and exfiltration-shaped commands; deliberately overlaps a project's `permissions.deny`. |
| `hooks/path-rules.py` + `rules/` | Delivers path-scoped rules (the `.claude/rules/*.md` mechanism plugins otherwise cannot use). Core ships none; the language layers do. |
| `scripts/heavy-mode.py` | Builds, test runs and linters obey the computer's own switch for agents, `agents-load` (Normal / Max); where it is not installed, nothing changes. A PreToolUse hook puts `agents-load heavy --` in front of each heavy command of a shell line and corrects a number of jobs written by hand (`-j 6`), so neither the agent nor its subagents have to remember it. Keeping the agents to a few processors in Normal is the work of `agents-load` itself. What may take the same lock or live long (a project's script, `make`, `npm run x`, `cargo run`, a line with another `flock`) stays out of the queue, only its number of jobs is corrected, and so do the checks of the mission runner and of `v1rus-accept`: their time limits must not run out while waiting. Not covered: a fixed `-j N` inside a script file, and work inside `ssh` or a container. **Turn it off:** `V1RUS_HEAVY=0` in `env` of `~/.claude/settings.json`. |
| `skills/v1rus-*` | The rulebook, loaded on demand: `v1rus-workflow` (gates, task routing, testing strategy), `v1rus-code-policies`, `v1rus-sources` (trust tiers), `v1rus-logging`. Code search is the separate `ast-index` plugin. |
| `skills/` (process) | `check` (verification gate), `finalize` (quality loop), `write-spec`, `write-plan`, `write-tests`, `generate-test-plan`, `multiexpert-review`, `research`, `interview`, `evaluate-dependency` (the dependency gate). |
| `agents/` | Twelve stack-agnostic workers, one per kind of work: `explorer` (code search, instead of the built-in Explore), `planner` (plan + test plan, instead of the built-in Plan), `designer`, `implementer`, `test-writer`, `verifier` (build and tests), `reviewer` (diff review), `expert-reviewer` (one agent, lens `architecture` / `security` / `product` / `performance`, lenses in `references/lenses/`), `researcher`, `challenger` (critic / red-team pass on a plan or spec), `acceptor` (independent acceptance), `jira-fetcher`. Stack knowledge lives in the stack layers' skills, not in per-stack agents. |
| `commands/mission.md`, `commands/mission-step.md`, `scripts/v1rus-mission`, `hooks/mission-hooks.py` | Missions: a T3 task runs milestone by milestone, one fresh `claude -p` session per step of `mission.json`. Only the active milestone is planned in detail; the mission revises its own plan (planning sessions, step splits, found work) inside fixed requirements. The runner builds after each step without tests, runs the whole suite once at the end of a milestone and once more with the slow tests at the end of the mission (*When tests run* in `skills/v1rus-workflow/`; `validate` refuses a plan with tests in a step), reviews each milestone with a light `finalize`, waits out usage limits and network outages, takes turns with the other missions of this computer (free memory and disk, `~/.config/v1rus/limits.json`), resumes a cut-off session, survives a pause of any length (a frozen runner counts no paused time towards a limit, repeats the check the pause broke and loses no attempt), needs nobody between the start and the report (a "night mission" is the same thing said aloud), pauses only when the plan grows on its own a second time (not by a split or by work the developer added) or the cost cap is reached, and pushes the branch at the end. `/mission status \| watch \| resume \| add \| stop`; the session that starts a mission watches it by default, and a new session in the project picks it up or mentions an interrupted one. On Linux `--detach` runs the runner as a user systemd service, so closing the launching session does not end the mission. |
| `commands/review.md` | `/review` — standalone read-only review of a path, module or the working diff, with automatic expert escalation. |
| `skills/feature-pipeline/` | The multi-agent feature factory: plan → design? → confirmation gate → implement → tests → verify loop → `finalize` → report, milestone commits, push of the task branch, resume via `STATE.md`. No user-chosen modes: `/feature` triages the task into a tier (T0–T3) and gathers all its questions in one opening interview; the *Tier and questions* section is the single source. `references/agent-resolution.md` binds roles to agents. |
| `commands/feature.md`, `commands/bugfix.md` | `/feature` (manual or Jira-sourced requirements, self-triaged) and `/bugfix` (red-green with a mandatory debug artifact) — the pipeline entry points for large multi-step work. Small and medium changes are done in the main session. |
| `skills/acceptance/`, `agents/acceptor.md`, `scripts/v1rus-accept`, `hooks/accept-guard.py` | Acceptance that does not trust the author. Every criterion gets a check in `acceptance.json` before the code; the script runs the checks on a clean copy of the commit, proves that a regression test fails without the fix, and notices flaky checks, weakened tests and a changed contract. A fresh acceptor judges whether each criterion is proved, another one looks for what else could have broken (a second one for the non-obvious, when the change is risky), and the script writes the reports: `REPORT.html` with before/after pictures, a page for a tester, `REPORT.md` for git. A pipeline task is finished only when `v1rus-accept finish` says so; a push is never blocked. A tracker, a report viewer or a device tool of your own connects through an adapter (`references/adapters.md` of the skill). The hook lets only the acceptor record judgements and names an unfinished task once. |
| `scripts/request-words.py` | What the developer asked and what the agent promised. Before the work the agent writes one line, «Беру в работу: …», with its own choices named as its own; it stops nothing. The final report opens with «Сделано всё.», or with «Не сделано из взятого:» and a table «Что | Почему» of what is not done. The script reads the developer's words and the promises back from the session's log: after a compaction (every promise no report has settled yet, up to 2400 characters, the oldest and the newest first), in every session of a mission (from `request.md` and the `- Promise:` line of `STATE.md`) and in the acceptor's brief, where a coordinator's assignment stands apart from the words it quotes. **Turn it off:** `"promise": false` in the project's `.claude/acceptance.config.json`, or `V1RUS_PROMISE=0` in `env` of `~/.claude/settings.json` for every project. The rule leaves the charter, the reminders and the report lines stop; the acceptor still sees the developer's words apart from the coordinator's. |
| `scripts/v1rus-look` | A medium change made without a pipeline. The script, not the agent, measures what the session changed (from 25 product lines, more than 3 files, or a few lines around login, money or storage); before the agent stops, a fresh acceptor reads the developer's own words and the diff and tries the change. Small changes stay as they are. `"look": false` in `.claude/acceptance.config.json` turns it off, the gate below included. |
| `scripts/v1rus-look`, the gate on "done" | A worker's completion report (`orca orchestration send --type worker_done`) is refused while a medium change of the session, in any repository it worked in, has no independent look that still fits the code (a fix of up to 20 lines after it does, for a big change up to a tenth of it, never more than 100; generated files and `examples/` do not count). A look is one by the acceptor, or by `v1rus-core:reviewer` when it opened the changed files: a SubagentStart hook notes the code at its start, its verdict and what it opened are read from its own log, the author records nothing. `expert-reviewer` does not count: it sees one lens. A `/feature` or `/bugfix` with a contract passes once `v1rus-accept finish` accepted it. Otherwise the report goes through when it says so openly, in any plain wording: «Независимой проверки не было: <почему>», «Ревью не проводилось», «Приёмка не пройдена: …», «Задание не закончено» in the subject, or, for problems left open, «Независимая проверка: остались проблемы, <какие>». The words have to stand in the report itself (its subject, text or file) or in another letter to the coordinator sent by the same command. Changes somebody else made in a shared folder: «Изменения в <папка> не мои». Small changes and missions at work pass untouched, and so does a report with `--outcome failed`; the next assignment of the same session is measured anew. **Turn it off:** `"done_gate": false` in the project's `.claude/acceptance.config.json`, or `V1RUS_DONE_GATE=0` in `env` of `~/.claude/settings.json` for every project; the reminder at Stop stays. |
| `skills/design/`, `scripts/v1rus-opendesign` | Work inside the style the developer made in a design tool: takes a finished design from OpenDesign into the repo's `design/` package, and orders a missing screen in that style. A mission accepts such a screen by checks and marks it provisional; without a style the step waits for the developer. The script finds a local OpenDesign (the developer's MCP registration, or the folder they named once; it asks when there is neither), starts it when it is down, orders the screen and checks it against the tokens. |
| `commands/mvp-init.md` + `references/mvp-blueprint.md` | `/mvp-init` — scaffold a new application from a product description: brief, stack choice, scaffold plan, mandatory gate, bootstrap, the generated project `CLAUDE.md`, a green build, and an MVP backlog of ready-to-run `/feature` commands. Stack-agnostic; the technology knowledge comes from the stack layer's `*-mvp-blueprint` skill, whose contract lives in `references/mvp-blueprint.md`. |

## Design notes

**Why hooks carry the rules.** Claude Code plugins have no `CLAUDE.md` and no `rules/` component —
the plugin reference states that a plugin-root `CLAUDE.md` is not loaded as project context, and
that plugins contribute context through skills, agents and hooks only. So the always-on baseline is
a `SessionStart` hook returning `additionalContext`, and file-type-scoped rules are a `PreToolUse`
hook. Everything else is a skill, loaded by description when it is actually relevant.

**Layering.** `v1rus-core` knows nothing about its consumers. Downstream plugins declare
`"dependencies": ["v1rus-core"]` (an **array**, per the manifest schema — not an object map) and
Claude Code installs and enables it transitively.

**Requirements.** `python3` on `PATH` for the hooks. On Windows without a `python3` shim, either run
Claude Code under WSL or create the alias — the hooks fail open (a hook that cannot start does not
block the session), but the charter and the guards will not be active.

**Pipeline portability.** The pipeline ships the process; the project supplies the names. Every agent
reads the target project's `CLAUDE.md` for module paths, build and test tasks, and type names — nothing
project-shaped is baked in. A project that already has its own `/feature` keeps it: plugin commands are
namespaced (`/v1rus-core:feature`), so both can coexist until the project copy is retired.

**Project overrides.** A project's own `CLAUDE.md` and the developer's explicit instructions win over
the charter. Conflicts are stated once, then resolved in the project's favour.

The same precedence holds for rules and skills: the project wins, the harness gates and hard rules
(`git-guard`, `secrets-guard`, the workflow gates) still apply.

| In the project | What the model gets |
|---|---|
| `.claude/rules/<name>.md`, same name as a plugin's `rules/<name>.md` | Only the project rule: `path-rules.py` skips the plugin copy, globs included. Claude Code loads the project copy itself on Read/Write/Edit; for a shell write (and always on Codex / OpenCode) the hook injects it, if its `paths:` match. Use it to replace a rule or change where it applies. |
| `.claude/rules/<other>.md` | Both: the project rule adds to the plugin's; on a conflict the project's wins. Prefer this: plugin updates keep arriving. |
| `.claude/skills/<name>/SKILL.md`, same name as a plugin skill | Both are listed (plugin skills are namespaced); the project copy is the one to use for content. A copy of a gate skill (`finalize`, `check`, `v1rus-workflow`) does not switch off the v1rus gates. |

The project is `CLAUDE_PROJECT_DIR` (or the session's cwd) and its ancestors up to its git root —
where Claude Code reads `.claude/rules/` from. A file outside it (an added directory, a sibling
repository) keeps the plugin rules. A replaced copy no longer follows plugin updates, so at session
start, after `/clear` and after a compaction each plugin's `path-rules.py` reports, one line each,
which of its rules and skills the project replaces, and `inject-charter.py` flags a
`.claude/skills/<dir>/` without `SKILL.md` (not loaded as a skill). Nothing is printed when nothing
collides. On Codex and OpenCode only the rule replacement works; the start-of-session report is
Claude Code only.
