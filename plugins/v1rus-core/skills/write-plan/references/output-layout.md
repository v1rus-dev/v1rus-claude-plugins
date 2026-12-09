# Output layout & hand-off

## Paths

| File | Lifetime | Committed? | Purpose |
|---|---|---|---|
| `.claude/tasks/<slug>/plan.md` | Permanent | Yes — reviewed in the PR | Technical approach, affected files, decisions, risks. |
| `.claude/tasks/<slug>/tasks.md` | Permanent | Yes | Ordered task checklist with dependencies + per-task acceptance. |
| `.claude/tasks/<slug>/progress.md` | Permanent (volatile content) | Yes — the execution ledger / audit trail | Volatile status + learnings log. Split from the stable plan so execution churn never rewrites the design. |
| `.claude/tasks/<slug>/plan-state.md` | Operational | No — delete after | Investigation findings, review-cycle log. |

Spec = *what* (`docs/specs/`, permanent), plan = *how* (the task folder). Both are committed: their
value is being reviewable in the PR and resumable later.

Slug derivation: see `SKILL.md` Phase 0.1.

## Status lifecycle

`plan.md` frontmatter `status`: `draft` → `approved` (Phase 4 on PASS/CONDITIONAL). On
`review_verdict: escalate`, leave `status: draft` and stop with the blocking open questions
surfaced.

`review_verdict`: `pending` → `pass` | `conditional` | `escalate`, written by the Phase 3 loop (and
by the profile receipt).

## Confirmation message (default, autonomous)

One sentence, e.g.:

> Plan saved to `.claude/tasks/offline-mode/plan.md` (review: PASS, 7 tasks). Starting with T-1 —
> add the offline cache layer.

No approval prompt.

## Hand-off rules

- Do **not** auto-invoke downstream skills beyond executing the tasks (SKILL.md Phase 5); the
  quality skills (`write-tests`, `check`, `finalize`) are run as their own steps. (The mandatory Phase 3 inline `multiexpert-review` call and the Phase 3.5 adversarial
  red-team Agent call are the review gate built into this skill, not downstream chains — these are
  the sanctioned in-skill invocations.)
- `progress.md` is the live ledger: as each `T-N` lands, check its box and append a one-line
  learning. The implementer commits plan + code together so the PR shows the plan that produced the
  change.
- `finalize` anchors its `reviewer` pass on the same plan. No extra wiring needed beyond writing the
  file.
