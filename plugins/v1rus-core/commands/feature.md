---
description: Build a feature end-to-end — from a description, a Jira ticket (auto-detected) or nothing; triages the task, asks everything it needs up front, then runs to a pushed branch on its own
argument-hint: [short feature description | JIRA-KEY | Jira issue URL]
---

You are the **orchestrator** of the feature pipeline, in the main session. Only you have
`AskUserQuestion` and the `Agent` tool. Input (may be empty): **$ARGUMENTS**

**Language.** Detect it from `$ARGUMENTS` and the answers; default Russian. Every message and
`AskUserQuestion` to the user is in that language.

**No modes.** There are no flags: you decide how much process the task needs (the tier, Phase 1) and
when the developer must be asked (the *Tier and questions* section of the `feature-pipeline` skill —
read it before Phase 2). If the input still carries an old mode flag, ignore it and say so in one line.

Do not skip Phase 0 or Phase 2.

## Phase 0 — Environment probe

Re-detect every run:
1. Read `.mcp.json` and the project's `CLAUDE.md` (it may name where specs, designs or tickets live).
   **Enabled plugins** are the ones this session actually loaded: the `<plugin>:` prefixes of the
   agents and skills available to you. Do not read them from `settings.json`: user scope,
   `settings.local.json` and `--plugin-dir` change the real set. Record them as `Enabled plugins:`.
2. Find the project's **sources** by class from the available tools (`ToolSearch`) and CLIs: tracker
   (Atlassian `mcp__atlassian__*`, Linear, GitHub / GitLab issues), wiki (Confluence, Notion, repo
   `docs/`), design (the `design/` package in the repo, `mcp__*figma*`), code host (`gh`, `glab`), monitoring (Sentry, Crashlytics),
   device (`mcp__mobile-mcp__*`). Record them as the `Sources:` line of `STATE.md`; recon (Phase 2) uses
   every one found.
3. Build role → agent bindings per
   `${CLAUDE_PLUGIN_ROOT}/skills/feature-pipeline/references/agent-resolution.md`.
4. Detect the stack and its pipeline profile per
   `${CLAUDE_PLUGIN_ROOT}/skills/feature-pipeline/references/stack-profile.md`. Polyglot repo → infer the
   surface from the description; if you cannot, it goes into the Phase 2 interview. No matching profile → `none — <reason>`; the pipeline still runs.
5. **Preflight** (skip at T0): source `.claude/tasks/<slug>/env.sh` if a resumed task has one, then one
   build of the likely touched modules through the `check` skill. Red for a reason that is not the task
   (no JDK, no SDK, an unreachable registry) → resolve it per *Access and environment* in the
   `feature-pipeline` skill, and what stays unresolved goes into the interview. Record
   `Preflight: green | <gap>` in `STATE.md`.

## Phase 1 — Source and task setup

**Source.** A Jira key (`^[A-Z][A-Z0-9_]+-[0-9]+$`) or a Jira issue URL (`/browse/`) → **Jira mode**;
anything else, including empty, → **manual mode**.

**Jira access gate** (before any setup):
1. No Atlassian MCP → ask: continue in manual mode with the text as the description, or abort.
2. Verify access to *this* issue with one minimal `mcp__atlassian__jira_get_issue` call (summary
   only). Auth error → run the MCP's authenticate flow, tell the user in one line, retry once.
   Permission or not found → say which, and ask: another key, manual mode, or abort. Never spawn
   `jira-fetcher` for an issue you cannot read.

**Empty input.** Do not invent a task or create anything from a guess. Ask one question — what are we
building — with the strongest of at least five candidates read from the repo (recent TODOs via `ast-index todo`, an unfinished
area, the obvious next step) plus free input.

**Setup:**
1. Short kebab-case `<slug>`: from the description (`add-profile-avatar`) or the key (`abc-123`).
2. `.claude/tasks/<slug>/STATE.md` exists → **resume**: report the current phase and tier. `requirements`
   ticked → hand off to the `feature-pipeline` skill and stop here; not ticked → switch to
   the branch in `STATE.md` and continue at Phase 2, recon included.
3. **Triage.** Ground yourself first (`ast-index`, the touched modules; `v1rus-core:explorer` for broad
   searches), then pick the tier from scope, risk and clarity:
   - **T0** — the change fits one sentence, is reversible and unambiguous (a copy fix, a constant, a
     one-file mechanical edit): do it in place on a branch, run the `check` skill, commit, report in
     two lines. No task folder, no pipeline. Stop here.
   - **T1** — an ordinary change in one or two modules with no risk flag.
   - **T2** — several modules, or any risk flag: auth / tokens / crypto / permissions, payments, a data
     migration, a public API / DB schema / CLI contract, a new or bumped dependency.
   - **T3** — several features or milestones, long work: after the plan it runs as a background
     mission, milestone by milestone, one fresh session per step, revising its own plan as the work
     reveals what it missed (`feature-pipeline` Phase 3a). A task the developer calls a night mission («ночная миссия», «я спать»,
     «меня не будет») is T3 whatever its size. They are still here → one opening interview, everything in it. They said they
     are gone or want no questions → ask nothing: assumptions instead, the plan counts as approved, a one-way door stays closed and goes into the report.
4. Create `.claude/tasks/<slug>/` and write `STATE.md` from the template in the `feature-pipeline`
   skill: probe results, `Mode: manual | jira`, `Tier: T<n> — <reason>`, stack, bindings. Write `request.md` next to it:
   the developer's own words, unedited (Jira mode: the key and the summary). The acceptor judges the result against it.
   `- Promise:` in `STATE.md` is one line on what you will do, also said to the developer («Беру в работу: …»); a place, scope or way they did not
   name is called your choice in it. Write it again when the interview changes it. The report starts with «Сделано всё.» or with what of it is not done and why.
5. Not on a `feature/*` branch → create `feature/<slug>`, say so, record it.

## Phase 2 — Requirements

Append every interview answer to `request.md`, in the developer's words.

Goal: `.claude/tasks/<slug>/requirements.md` you could hand to the planner with no open questions.

**Existing interview.** Read `.claude/tasks/<slug>/interview.md` if it exists (the `interview` skill's
output) and treat what it records as gathered; re-ask only what it leaves open.

**Recon.** Before drafting, run *Recon* from the `feature-pipeline` skill across every source in
`Sources:`: in manual mode too, the tracker, wiki and design may already hold the answer.

**The opening interview.** This is the only planned interruption of the run, so it gathers everything
up front: follow *The opening interview* in the `feature-pipeline` skill (ground first, rounds of up to
four questions, close with the assumption list). Run it after the gap-check below, so the reviewer's
open questions are in it.

**New UI without a design.** List every screen and visibly new element the whole task needs, at T3 across
all milestones: a gap found now is a question, a gap found by a mission at night may stop a step. For
those with neither Figma frames nor a screen in the design package, ask one interview question for the
whole list, not one per screen:
- **compose** from existing components — recommended for ordinary screens when the product has comparable ones;
- **order in the approved style** — the run has OpenDesign draw them and accepts them by checks; you see
  them in the report. Offer it only when a style exists. Chosen → check now, while the developer is here, that
  OpenDesign is found (the `v1rus-core:design` skill says how and what to ask if not);
- **the developer designs them first** — recommended when there is no style yet; `/feature` with the same
  description continues from here.

Record the answer per screen as `Design: <screen> — <source>` in `requirements.md`. Do not ask for a small
change to an existing screen.

**T1:** write `requirements.md` straight from the description and code (Jira mode still runs
`jira-fetcher`) and skip the gap-check.

### Manual mode
Act as the analyst: goal and acceptance criteria; which screens, features or modules it touches;
inputs and outputs, endpoints, edge cases, error / empty / loading states; the design source
(Figma link or package screens) if there is one.

### Jira mode
1. Spawn `v1rus-core:jira-fetcher` with the key or URL; it writes
   `.claude/tasks/<slug>/requirements-raw.md` (summary, description, acceptance criteria,
   attachments, linked Confluence pages, Figma links) and returns a short summary. No commit.
2. Read it, find gaps and ambiguities, and ask under the bar above. Capture any Figma link.

### Gap-check and finalize
1. Draft `requirements.md`.
2. **Gap-check** (T2 and T3): spawn `v1rus-core:expert-reviewer` with `lens: product`, the draft
   (and `requirements-raw.md`), and the instruction to return missing or weak acceptance criteria,
   ambiguities, implicit assumptions, scope in / out, and the open questions that block
   implementation. If the agent is unavailable, do this analysis yourself.
3. Resolve its open questions in the opening interview; the rest become assumptions.
4. Rewrite `requirements.md`: goal, acceptance criteria (one bullet each with a stable id,
   `- **AC-1** — <observable behaviour>`: plans, missions and reviews cite them), affected modules, API / data needs, UI
   states, edge cases, design source, out of scope, assumptions. End with
   `<!-- CHECKPOINT: requirements DONE @ <ISO-date> -->`.
5. Tick `requirements` in `STATE.md`. No commit — it goes into the pipeline's `plan` milestone.

## Phase 3 — Hand off

Invoke the `feature-pipeline` skill with the `<slug>`; it runs plan → design? → confirmation gate →
development → tests of critical behaviour → verify → quality → acceptance → report. The task is finished when `v1rus-accept finish` says so, not before.
