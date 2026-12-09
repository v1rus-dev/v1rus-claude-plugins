# Agent resolution

How `/feature`, `/bugfix` and the `feature-pipeline` skill bind each role to an agent. Agents ship in
plugins and are invoked plugin-qualified (`v1rus-core:planner`).

## Invariants

1. **Self-sufficiency.** With only `v1rus-core` installed, every role has a closure: a core agent or
   an inline orchestrator routine. The pipeline completes end to end.
2. **Upward-only escalation.** Only the orchestrator (it alone has the `Agent` tool and sees the
   available-agent inventory) may swap a core agent for a discovered one, and only when the discovered
   agent's description names this task's domain clearly more narrowly. Tie or doubt → keep the core
   agent. A general-purpose agent never beats a purpose-built one.
3. **Escalated agents keep the contract.** Advisory agents return findings and never edit product
   code; implementation agents write to the working tree. Nobody but the orchestrator commits.
4. **Subagents recommend, the orchestrator decides.** A subagent ends its result with
   `RECOMMENDED-ROLE: <role> — <one-line task>` lines (or `RECOMMENDED-ROLE: none`); the orchestrator
   binds each.
5. **Every binding is recorded** in `STATE.md` → *Agent bindings* and surfaced in `REPORT.md`:
   agent or `inline`, core or escalated, one-line reason. Degradation is never silent.

## Roles

| Role | Core binding | Notes |
|---|---|---|
| Jira fetch | `v1rus-core:jira-fetcher` | Only when the Atlassian MCP is reachable. |
| Project-sources recon | `v1rus-core:researcher`, `focus: project-sources` | Inline, with a few direct reads, when only one source is connected. |
| Requirements gap-check | `v1rus-core:expert-reviewer`, `lens: product` | Inline analysis by the orchestrator if unavailable. |
| Plan + test plan | `v1rus-core:planner` | Never escalates; specialises through the stack profile. |
| Design spec | `v1rus-core:designer` | Optional phase. |
| Implementation | `v1rus-core:implementer` | The stack profile may name its own engineer agent as an escalation target (its *Implementation escalation targets* section); same contract. |
| Test writing | `v1rus-core:test-writer` | Never escalates. |
| Build / test run | the agent the profile names, else `v1rus-core:verifier` | See *Test run* below. |
| Code review | `v1rus-core:reviewer` | Inline orchestrator review only as a last resort, recorded as degradation. |
| Expert review | `v1rus-core:expert-reviewer` with `lens: architecture \| security \| product \| performance` | One agent per lens, in parallel. |
| External research | `v1rus-core:researcher` or the `research` skill | |
| Multi-file code search | `v1rus-core:explorer` | Instead of the built-in Explore. |

Escalation applies only to implementation and expert review. Planning, test writing, quality
(`finalize`), report and Jira fetch stay on their core binding: they specialise through the stack
profile, and forking them per stack would fork the pipeline.

## Discovery (Phase 0)

For each role, record the core binding, plus a discovered agent when it clearly wins under
invariant 2. Discovery is by description, never by a hardcoded name.

## Project skills and agents

The pipeline, its gates and the plugin rules stay authoritative. Skills and agents the developer made
in the project's `.claude/` (often for one kind of task, such as a redesign approach) are task
knowledge the pipeline must find and use, not a replacement for it.

- **Project skills** (`.claude/skills/`): at Phase 0 list those whose description matches the task
  and record them under *Agent bindings* as `project skills: <names>`. Name them in the prompt of every
  planner, designer, implementer, test-writer and reviewer call ("apply the project skill `<name>` for
  <area>"); the planner builds the plan on them. Where one contradicts a plugin rule or a gate, follow
  the harness and list the conflict in the report for the developer.
- **Project agents** (`.claude/agents/`) are discovered like plugin agents and bound under invariant
  2: only for implementation or expert review, only when clearly narrower for this task, and they keep
  the role's contract.
- **Project rules** (`.claude/rules/`) are injected by Claude Code itself; nothing to bind.
- Nothing in the plugins names a project skill or agent, so the developer can rewrite or replace them
  at any time without breaking the pipeline.

## Model per task

Agents without a `model` in their frontmatter run on the session's model by default. The
orchestrator chooses per call (the `Agent` tool's `model` parameter) from the work, not by habit:

- **Session model** (no override): planner, designer and challenger (they make the decisions), and
  any call at complexity ≥ 9 or with a risk flag (auth, tokens, payments, migrations, public API).
- **`sonnet`** by default: implementer and test-writer (they execute a plan that already fixed the
  design), reviewer and expert-reviewer.
- **Escalate on failure:** when a `sonnet` implementer's or test-writer's result fails verification
  twice in a row, re-dispatch that work on the session model and record it.
- Agents that pin a model in frontmatter (explorer, verifier, researcher, jira-fetcher) keep it.
- Record a non-default choice in *Agent bindings* (`reviewer — sonnet (T2, no risk flag)`).

Missions choose per step in `mission.json` (`"model"`; see the feature pipeline, Phase 3a).

## Test run

Running a build needs the stack's commands and must stay out of the orchestrator's context.
`v1rus-core:verifier` takes the task names from the project's `CLAUDE.md` and the stack profile, so
it closes the role for any stack whose project documents its commands. A stack layer that ships its
own test-run agent names it in its profile's *Verification* section, and that agent is bound instead. If neither
the profile nor `CLAUDE.md` gives the commands, the verifier reports `blocked`: at complexity ≥7 stop
rather than declare tests green.

## Dispatching read-only reviewers

`reviewer` and `expert-reviewer` cannot write files. Tell them to return the complete structured
report as their final message; the orchestrator persists it.
