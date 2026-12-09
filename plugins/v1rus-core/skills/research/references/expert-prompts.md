# Research Consortium — launch prompts

Phase 2 launches every selected track in one parallel message. Tracks never see each other's
findings. Every prompt carries: *"Respond in the same language as the research topic description."*

> Intentional overlap with `../../write-spec/references/research-prompts.md`, which holds an
> enriched superset of the Codebase / Architecture prompts. Kept separate so each skill stays
> self-contained. External-source method is shared via the `researcher` agent and the
> `v1rus-sources` skill (§ *Tool discovery & multi-channel use*), not restated here.

## External tracks — `v1rus-core:researcher`

Web, Docs and Dependencies are three **independent** `researcher` calls, one `focus` each (never
merge them into one call: independence is the synthesis-bias guard). Model and effort are pinned in
the agent.

```
focus: {web | library-docs | dependency-intelligence}
topic: {topic}
constraints: {known boundaries — KMP-only, no new deps, pinned versions, deadline}

Investigate only your focus class for this topic, per your standing instructions
(discover available channels → query all relevant ones → cross-check by tier → report
without synthesizing). Respond in the same language as the topic description.
```

| Track | `focus` | Covers |
|---|---|---|
| Web | `web` | industry practice, trade-offs, pitfalls, real-world examples, last-12-month developments |
| Docs | `library-docs` | API reference, guides, changelogs, migration/compat, version-specific behaviour |
| Dependencies | `dependency-intelligence` | current vs latest versions, CVEs, platform compat, health, alternatives |

## Codebase — `v1rus-core:explorer`

```
Investigate the codebase for everything related to: {topic}

Find and report:
1. Existing code that relates to this topic (classes, interfaces, modules)
2. Current patterns and approaches used for similar concerns
3. Dependencies already in the project that are relevant
4. Module boundaries and layers that would be affected
5. Any existing TODO/FIXME comments related to this topic

Check build files, configuration and test code too.
Respond in the same language as the research topic description. Structure: overview,
then findings grouped by category, with path:line evidence.
```

## Architecture — `v1rus-core:expert-reviewer`, lens `architecture`

```
lens: architecture
Artifact: research topic (no plan yet) — evaluate the architectural implications of: {topic}

Analyze:
1. Which modules and layers would be affected?
2. Does this align with the current architecture, or does it require structural changes?
3. Dependency direction — would this introduce any problematic dependencies?
4. API boundaries — what contracts need to change or be created?
5. Integration points — where does this touch existing abstractions?

Read the relevant module structure and build files before making judgments.
Respond in the same language as the research topic description.
```
