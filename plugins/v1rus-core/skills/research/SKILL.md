---
name: research
description: |-
  Research Consortium: parallel independent investigation of a topic before implementation (codebase, web, docs, dependencies, architecture), merged into one report. Use for "research", "investigate options", "feasibility", "compare approaches". Not for code review or debugging.
---

# Research

Parallel investigation of a topic before implementation: up to five tracks run independently, then
the orchestrator merges them into one report.

**Core invariant: agents that gather never synthesize.** Each gatherer runs in isolation with no view
of the others; only the orchestrator merges. That separation is what makes the consortium worth its
cost — preserve it in every change. A post-synthesis review (Phase 4) is defence in depth.

**All dialogue with the user happens in chat via `AskUserQuestion` — never in files.** The saved
report is a handoff artifact for downstream skills; it never holds questions, "TBD — ask user" or
draft hedges.

## Phase 1 — scope

Extract topic, context (why now) and constraints (platforms, no new deps, deadline). Select tracks:

| Track | Include when |
|---|---|
| Codebase | the topic touches existing code, patterns or modules |
| Web | it compares against practice outside our code, involves external libraries/protocols whose practice may diverge from the codebase, needs benchmarks or post-mortems, or asks for "industry consensus"; skip for purely internal topics |
| Docs | specific libraries/frameworks with external documentation are involved |
| Dependencies | adding, replacing or evaluating dependencies |
| Architecture | module boundaries, layer design or API contracts are affected |

**Clarifying questions.** Only for a blocker: the scope has several valid readings that change the
tracks or success criteria, or a missing constraint flips the decision. Ask them up front in rounds of up to four
(`AskUserQuestion`, 2–4 concrete options each, recommended first), fold the answers in, re-run Phase 1. Do not ask about mild gaps the
tracks will fill, style, or what Phase 4 would catch. When proceeding without asking, state the
assumed scope.

**Minimum two tracks.** With one track the merge machinery buys nothing — redirect and exit without
creating artifacts, saying so in one line:

| Single track | Redirect to |
|---|---|
| Codebase | one `v1rus-core:explorer` call |
| Docs | a library-docs lookup tool directly |
| Dependencies | the `evaluate-dependency` skill or a version lookup tool |
| Architecture | `v1rus-core:expert-reviewer` with `lens: architecture` |
| Web | answer inline with web search (or from training knowledge, stating the limitation) |

## Phase 2 — launch

Slug: kebab-case from the topic. Paths: report `.claude/tasks/<slug>/research.md`, state
`.claude/tasks/<slug>/research-state.md`. The state file buffers findings so the run survives
compaction; the report is the only lasting output.

Launch every selected track **in one message** (prompts: [`references/expert-prompts.md`](references/expert-prompts.md)):

| Track | Agent |
|---|---|
| Codebase | `v1rus-core:explorer` |
| Architecture | `v1rus-core:expert-reviewer`, `lens: architecture` |
| Web / Docs / Dependencies | `v1rus-core:researcher`, one independent call per `focus` |

Before launching, write the state file: topic, context, constraints, `Status: investigating`, a
checklist of the five tracks (`launched | skipped: reason`), and an empty *Findings* section for the
orchestrator's own buffering.

## Phase 3 — synthesize (in memory)

Do not write the report yet — the synthesis stays mutable until Phase 5. Cross-reference for
**convergence** (independent agreement — strongest signal), **contradictions** (surface, never paper
over), **gaps** (nothing covered it) and **dependencies between findings**.

Report structure (written in Phase 5):

```markdown
# Research: {topic}

Date: {date}
Experts consulted: {tracks that ran}
Auto-review mode: {product-review or tech-sanity}

## Problem / Question Summary
## Approaches Found
### Approach 1: {name}
- **Description / Trade-offs / Evidence (which tracks) / Compatibility**
### Side-by-side comparison   (effort, maintainability, compatibility, risk; omit if one approach dominates)
## Library / Dependency Recommendations   (library, version, platforms, vulnerabilities, notes)
## Risks and Concerns   ({risk — severity: critical/major/minor})
## Recommendation   (preferred approach, citing track findings)
## Known Unknowns   (external factual gaps nobody in the session can resolve now; who/when could; omit if none)
## Sources
```

Lay out 2–3 viable approaches before recommending; if only one is viable, say why the others fell.

## Phase 4 — auto-review

Pick one mode and record it in the header:

- **`product-review`** — the topic has a product/scope angle: MVP boundaries, time-to-market,
  user-facing trade-offs, SLA/cost/business risk, an implicit "what to build". Launch
  `v1rus-core:expert-reviewer` with `lens: product` on the synthesized report, asking: are all
  approaches evaluated with trade-offs; obvious alternatives missed; do risks cover technical and
  product concerns; is the recommendation supported by evidence; does *Known Unknowns* hold only
  external gaps and no questions for the user; does the recommendation fit practical constraints
  (time, team skills, maintenance). Severity critical/major/minor, same language as the topic.
- **`tech-sanity`** — purely technical topics ("which serializer", "sync vs async retries"); no agent.
  Self-check: ≥ 2 approaches (or a justified single one), risks with severity per approach,
  recommendation cites findings, every non-obvious claim has a source. Fix gaps silently.

Tie → `tech-sanity` (free); promote only if the recommendation hinges on a product judgement the
gatherers did not make. A failed checklist is a content gap, not a reason to switch modes.

Findings: none / minor → fold in and continue. Major, fillable from research → re-run that track and
re-review. Major, user-resolvable → ask in Phase 5.1. Major, unresolvable now → *Known Unknowns*.

## Phase 5 — resolve, save, summarize

1. **Clarify.** For anything that would change the recommendation: ask in rounds of up to four
   until nothing would change the recommendation; a remaining reversible choice becomes a stated
   assumption in the report. The state file may say `Status: awaiting-clarification`; questions and
   answers never go into files.
2. **Save.** `mkdir -p .claude/tasks/<slug>/`, write the report, set the state to `Status: done`.
3. **Summarize in chat** (≤ 30 lines, no tables or source lists): one sentence with topic, tracks and
   recommendation; 3–5 decision-relevant bullets; one line with the next step, framed as a proposal —
   e.g. plan and build (clear single task), plan then `/multiexpert-review` (complex approach), plan
   the fix (research found a bug), or present trade-offs and ask the user to pick (no clear winner).

## Stop and escalate

Scope explosion (report, propose narrowing) · contradictory requirements (ask which wins) · no viable
approach (say so) · missing access to internal systems, paid APIs or credentials (list them) ·
stale or conflicting sources (flag the uncertainty).
