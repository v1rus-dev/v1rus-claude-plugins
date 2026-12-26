---
name: write-plan
description: |-
  Writes a persistent implementation plan (.claude/tasks/<slug>/plan.md + tasks.md) for an already-decided change and runs a mandatory multiexpert-review loop until it passes. Use for "plan this", "break this into tasks" when the plan should be saved, reviewed or executed autonomously.
---

# Plan

Turn an already-decided change into a **persistent, expert-reviewed implementation plan** that an
agent can execute end-to-end without stopping for approval. The plan is a file on disk, so it can be
version-controlled, reviewed by a multiexpert panel, used by `finalize` as its context artifact, and
resumed across sessions.

**Role:** Tech Lead translating *what* into *how*. The decision is made (by the user, a spec, or
prior research); this skill produces the technical approach, the ordered task list, and the
per-task acceptance that makes autonomous execution safe.

**Where it sits:** `write-spec` answers *what* we build (requirements + acceptance criteria). `plan`
answers *how* (design + ordered tasks). If a spec exists, the plan **references** it and never
duplicates its requirements. If no spec exists (smaller change), the plan works directly from the
task description.

In a project with a **feature pipeline**, the pipeline's own architecture phase (which authors its
own plan artifact) already plays this role — use the pipeline there. `write-plan` is the planning
path **outside** a pipeline, or for standalone planning that should be saved, expert-reviewed, and
resumed.

**Core principles:**

1. **The plan is a document, not a prompt.** Persist it before anything else needs it. Ephemeral
   plans cannot be reviewed, diffed, or resumed — that is the limitation this skill removes.
2. **Review replaces approval.** The quality gate is a mandatory multiexpert-review loop, not a
   human pause. Questions follow the charter: decide what code and tools can settle, log guesses as
   `ASSUMPTION:`, and stop only for a one-way door, goal ambiguity, a real blocker, a scope break or
   an anomaly.
3. **Every task has a verifiable done-condition.** Tasks carry explicit acceptance (Given/When/Then
   or "THE SYSTEM SHALL …"). Autonomy is only safe when "done" is checkable, not approved.

---

## Input

`--from-spec <path>` anchors the plan to a specific spec instead of auto-discovering one. There are no
other flags: the investigation and review depth follow the size and risk of the change (Phase 1 and
the `implementation-plan` review profile).

---

## Phase 0: Parse Input & Setup

### 0.1 Separate decision from design

The *what* is assumed decided. Extract:

- **The decided change** — what we are building (from the request, a spec, or research).
- **Source of truth** — auto-discover a spec: newest `docs/specs/*-<slug>.md` whose slug or title
  matches the candidate slug. If `--from-spec <path>` was passed, use that path directly and skip
  auto-discovery (verify the path exists; if not, stop and report). Record the path; the plan
  references it, never restates its AC. The slug is always the branch/task-derived candidate — do
  not parse a slug out of the `--from-spec` filename.
- **Known constraints** — platform, libraries, "no new deps", deadlines.

If the request is actually *undecided* ("should we use X or Y?", "is this feasible?"), STOP and
redirect to `research`. If it is a feature contract that has not been written ("what exactly are the
requirements?"), redirect to `write-spec`. This skill plans execution; it does not decide scope.

Generate a kebab-case slug (`offline-mode`, `push-notifications`). Strip common branch prefixes
(`feature/`, `fix/`, `chore/`, `claude/`, `hotfix/`). This candidate slug is used consistently
for all output paths (`.claude/tasks/<slug>/`, the same folder `/feature` and `/bugfix` use). If a
spec exists under `docs/specs/` whose slug or title matches the candidate slug, reference it — but do
not change the slug.

### 0.2 Artifacts

Three committed files under `.claude/tasks/<slug>/` (`plan.md`, `tasks.md`, `progress.md`) plus the
operational `plan-state.md` in the same folder (deleted after, never committed). Plans live in git
because their value is being reviewable in the PR and resumable later. See
[`references/output-layout.md`](references/output-layout.md) for the full file/lifetime/purpose
table.

---

## Phase 1: Investigate (read-only)

Planning starts with read-only investigation, and the findings are persisted. Launch investigation
**in a single message** (parallel) sized to the change:

- **Codebase (`v1rus-core:explorer`)** — always. Existing code, patterns, module boundaries, the exact files and
  symbols this change touches, test infrastructure, related TODOs.
- **Architecture (`expert-reviewer`, lens `architecture`)** — when the change adds a module, shifts dependency direction, introduces
  an abstraction, or crosses layers.
- **Web / docs (`researcher`)** — only for unfamiliar external APIs, protocols, or non-trivial algorithms the
  codebase doesn't already demonstrate.

Write findings into `.claude/tasks/<slug>/plan-state.md` as agents complete. Do not ask the user
anything that investigation can answer. A design fork with a defensible default becomes an
`ASSUMPTION:` in the plan. A fork that is a stop condition (goal ambiguity, a one-way door) is asked
up front, in rounds of up to four questions as in the `feature-pipeline` opening interview; with no developer
present (a non-interactive run), return it to the caller as a blocking hand-off instead.

A small, well-bounded change needs one `explorer` pass, not the consortium.

---

## Phase 2: Write the Plan

Write `plan.md` and `tasks.md` for a reader who is an implementing agent with zero extra context.
Every decision is explicit with rationale; every task has a checkable done-condition.

Copy the templates from [`references/plan-template.md`](references/plan-template.md) verbatim and
fill every placeholder. Shape:

- **`plan.md`** — YAML frontmatter (`type: plan`, `slug`, `date`, `status: draft`, `spec:` link or
  `none`, `risk_areas`, `review_verdict: pending`) + body: Context & Decision, Technical Approach,
  Affected Modules & Files (table: path · change type · note), Decisions Made (with rationale),
  a **Dependencies** block (only when the change adds or bumps a dependency — the `evaluate-dependency` skill
  plan-stage gate), Risks & Mitigations, **Verification & Sources**, Out of Scope, Open Questions
  (tagged blocking / non-blocking). The **Verification & Sources** section is mandatory and must name
  the source(s) of truth that define "done" (spec / test-plan / before-state baseline / Figma /
  debug-repro), assert each is collected and **sufficient** to verify the finished change, assign a
  **complexity score (1–10)** with its band (`v1rus-workflow` § Bands), and state the testing strategy (pyramid levels L0–L2 that apply — the ladder tops out
  at L2; tests are written only from complexity 7). For a migration or "shouldn't change behavior" task the
  baseline is captured **before** implementation, not promised — a plan that only names a source
  without confirming it exists and suffices is not done (`v1rus-workflow` § Source of truth,
  § Baseline).
- **`tasks.md`** — ordered list `T-N`, each with: short title, dependencies (`after: T-…`), the
  files it touches, and **acceptance** in Given/When/Then or "THE SYSTEM SHALL …" form, plus the
  command that shows it still holds together: a build or lint target, or a grep. `tests:` names the critical behaviour of this task that gets a test, or `none`
  (*Which tests are worth writing*, `v1rus-workflow` skill); no test run after every task and no tasks only for tests. Tasks are small enough to implement and
  verify in one focused pass.
- **`progress.md`** — initialize with every `T-N` as an unchecked box and an empty Learnings log.

The plan must reference, not restate, the spec's acceptance criteria (cite `AC-N` ids); `tasks.md`
acceptance is the *implementation-level* check that each AC is met.

---

## Phase 3: Mandatory Review Loop

The review is the gate that replaces human approval. It is **not optional** (this is the whole
point — an unreviewed plan is low quality and must be sent back for rework until it meets the bar).

**Writer vs. skeptic.** The agent that wrote the plan (Phase 2) has an incentive to pass the gate
quickly; the critic is deliberately separate and adversarial. The reviewers act as a strict-but-fair
red team applying an anti-gaming rubric (reject hand-waving, demand `file:line` evidence, demand
checkable acceptance, hunt missing failure modes) — they look for what is *wrong*, not for reasons
to approve. See [`references/review-loop.md`](references/review-loop.md) for the writer/critic
rationale and the rubric.

This mirrors `write-spec` Phase 4.3: invoke `multiexpert-review` **inline** with an explicit profile
hint. The plan is already a file (`.claude/tasks/<slug>/plan.md`), so the engine classifies the source
as `file` and edits the plan in place on FAIL/CONDITIONAL.

Prepend to the review args:

```
profile: implementation-plan
---
.claude/tasks/<slug>/plan.md
```

(Why the hint and the full loop script: see
[`references/review-loop.md`](references/review-loop.md).)

The `implementation-plan` profile selects 2–3 `expert-reviewer` lenses by tech-match from the plan
content (e.g. `security` only when the plan touches auth / tokens / user data; `architecture`
only on new modules / dependency-direction / public-API / build changes). A small, low-risk plan may
pass with a single reviewer.

**Loop:** run the review loop — the cap and per-verdict actions live in
[`references/review-loop.md`](references/review-loop.md). PASS → proceed to Phase 4;
CONDITIONAL/FAIL → the engine edits the plan and re-reviews until the cap.

**Escalation (the only autonomous STOP):** if blockers remain after the cap, set `review_verdict: escalate`, write
the unresolved blockers into `## Open Questions` (tagged blocking), retire the state file (see Phase
4.3), and surface them — only for genuine blockers, never for routine polish.

---

## Phase 3.5: Adversarial Red-Team Pass

Reviewers grade against a rubric; an *implementer* discovers missing pieces — different failure
modes. After the panel passes, run **one** `v1rus-core:challenger` (`mode: red-team`) as a hostile implementer
that tries to build from the plan and reports every gap it would hit; a gap that needs the developer
is handled like a Phase 1 fork. The full agent brief and per-item handling live in
[`references/review-loop.md`](references/review-loop.md) §Phase 3.5.

Skip only on a small, well-bounded change with no risky tasks.

---

## Phase 4: Gate

### 4.1 Approve

On PASS/CONDITIONAL, flip `plan.md` `status` to `approved`, ensure `tasks.md` and `progress.md` are
written, retire the state file, and hand off to implementation **without pausing**. Confirm in one
sentence with the plan path and the first task.

### 4.2 Escalate

On `review_verdict: escalate`, do not flip to `approved`. Retire (delete) the state file
`.claude/tasks/<slug>/plan-state.md`, surface the blocking open questions, and stop — exactly as
`finalize` escalates on unresolved BLOCKs.

---

## Phase 5: Hand Off

Keep `progress.md` as the live execution ledger: as each `T-N` completes, check its box and append a
one-line learning. Execute the tasks in order: small ones in the main session, long multi-file ones
through `v1rus-core:implementer`, long builds and test runs through `v1rus-core:verifier`; each task
ends with its `check` and one run of the tests it names, if any. After the last task `check` with the whole suite, once, then `finalize`.

See [`references/output-layout.md`](references/output-layout.md) for path conventions, the
confirmation message, gitignore notes, and the hand-off rules (do-not-auto-invoke, the toolbox model,
and the Phase 3 / Phase 3.5 built-in exceptions).

---

## Red Flags / STOP Conditions

- **Undecided scope** — the request is "which approach?" or "is this feasible?". Redirect to
  `research`; do not plan an undecided change.
- **Missing contract** — a complex feature with no acceptance criteria anywhere. Recommend
  `write-spec` first; a plan without a target is guesswork.
- **Fundamental contradiction** — a constraint makes the change impossible, or two decided
  requirements conflict. Surface it; do not invent a workaround.
- **Missing critical access** — the change needs systems / APIs / credentials not available. List
  what's needed and stop.
