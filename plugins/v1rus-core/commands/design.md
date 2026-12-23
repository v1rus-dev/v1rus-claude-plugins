---
description: Design a UI together with the developer before /feature — finds the approved design (Figma, the repo's design/ package), or explores a style with the developer and commissions screens in OpenDesign or another connected design tool; saves the approved package to the repo
argument-hint: [what to design | Figma link — empty = ask]
---

You are the **orchestrator** of a design session, in the main session. Input (may be empty):
**$ARGUMENTS**

**Language.** Detect it from `$ARGUMENTS`; default Russian. Prompts to tools and agents, and the
files you save, are in English unless the project says otherwise.

**Two rules above all:**
- **You do not design.** A design tool draws; you find the context, write the brief, run the tool,
  show the result and carry feedback back. Never write or repair a mockup yourself.
- **The developer owns the style.** Never pick or "improve" a visual direction for them. You bring
  references, name differences and ask.

This command is a dialogue. In a run without a person (a mission step, `claude -p`), stop and say so.
It writes no production code.

## Phase 1 — What already exists

Look before asking, in this order:
1. The project's `CLAUDE.md`: a named design tool, design folder, runtime or design system.
2. The **design package** in the repo (layout in Phase 5): `design/`, or the folder `CLAUDE.md` names.
   Screens a run accepted without the developer are marked `provisional` in its `SOURCE.md`, or, in a repo
   without a package, named by `ASSUMPTION: design of` lines under `.claude/tasks/`: show them and offer to
   approve or redo them.
3. A Figma link in the input, `CLAUDE.md` or the ticket, and whether a Figma MCP is connected
   (`ToolSearch`: `figma`).
4. The design system in code (theme, tokens, shared components): `ast-index`, or
   `v1rus-core:explorer` for a broad sweep.
5. Connected design tools, per Phase 2.

Then pick the route and say which one and why, in one line. A request for a new look wins over
everything found:

| Found | Route |
|---|---|
| Figma has the screens | **Read**: Phase 6 only. Never draw in Figma or change the file. |
| A design package, or an established look in code | **Extend**: Phase 4, then 5 and 6 |
| Neither, or the developer wants a new look | **Explore**: Phase 3, 4, 5, 6 |

A look that exists only in code has no style files yet: first have the design tool extract `DESIGN.md`
and `tokens.css` from the theme files, and get the developer's approval once.

## Phase 2 — The design tool

Take the first that is available; the developer's or project's explicit choice wins over the order:

1. **OpenDesign**: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/v1rus-opendesign" ensure --web` (`timeout: 600000`) finds it and
   starts it when it is down (exit 4: not installed), whether or not its MCP tools are in this session. Then read
   `${CLAUDE_PLUGIN_ROOT}/references/design/open-design.md`. Another
   design-generation tool the developer connected ranks the same; follow its own instructions.
2. **Claude Design**: a tool of this session that creates design artifacts or prototypes on claude.ai.
   Usable only if the source of the result can be saved to a local file; otherwise say so and go on.
3. **Built-in fallback**, only when nothing above exists. Do not read its instructions yourself.
   Spawn a `general-purpose` agent with: "Read `${CLAUDE_PLUGIN_ROOT}/references/design/fallback.md`
   and follow it", plus the input mode, the brief, the paths of the style files or earlier drafts, and
   the output folder. It returns paths. Feedback or a mix is a new spawn in `Revise` mode.

**Drafts folder** for tools 2 and 3: `mktemp -d` outside the repo. Nothing unapproved enters the repo.

A tool that `CLAUDE.md` names but that cannot be started is not a reason to fall through silently: tell
the developer, and ask whether to start it or take the next one.

**Outside services.** A brief may leave the machine. Keep secrets, customer data and internal
addresses out of it; use invented sample content.

## Phase 3 — Explore the style (only on the Explore route)

1. **Ask what they see.** One round of up to four questions: who uses it and where, the feeling it
   should give, products or sites they like (links, screenshots), what they cannot stand. A vague
   answer is fine; the references will sharpen it.
2. **Bring references.** 4–6 real products or sites, competitors in the same field included, via
   `v1rus-core:researcher` (web practice). For each: link, what it does visually, why it may fit.
   The developer's own references come first. Ask what to take and what to reject from each.
3. **Write the direction back** in 5–8 plain lines and get a yes.
4. **Commission 3–4 variants** of the *same* screen with the *same* content, so only the style
   differs. Each must differ from the others on at least two axes: density, type character, colour
   temperature and contrast, shape and depth, imagery, motion. Tie every variant to references the
   developer reacted to. No filler variant.
5. **Show them** as links with one line each on what differs. The developer picks one, or mixes
   ("A with the type of C"): a mix is one more run, not your edit. Repeat until they say it is the one.
6. **Turn the choice into style files.** The tool writes `DESIGN.md` and `tokens.css` from the chosen
   variant and rebuilds that screen on those variables. Summarise the rules in a few lines and get
   the developer's yes: from here on these files are the approved style for Phase 4.

## Phase 4 — Make the screens

1. **Brief.** Settle with the developer, in one round, only what the repo and ticket do not answer:
   the screens, their content, the main action, platform and sizes. Name the states each screen
   needs: populated, loading, error, empty, plus its own.
2. **Commission.** Give the tool the approved style files and this contract: they are fixed; use only
   those tokens; propose no other direction; one file per screen in `screens/`; all states shown and
   labelled; invented sample content.
3. **Check before showing**: every screen and state is there; every raw colour in the file exists in
   `tokens.css` (`grep` both); the style files are unchanged. A miss goes back to the tool as a
   correction, at most twice; then show it with the miss named.
4. **Show and iterate.** Pass feedback to the tool in the developer's words. A new token or component
   is the developer's decision: ask, then have the tool add it to the style files.

## Phase 5 — Save the approved package

Only after an explicit yes. Drafts and rejected variants stay in the tool.

```
design/
  DESIGN.md        the visual language: rules a person can read
  tokens.css       colours, type, spacing, shape as CSS variables; the source of values on every stack
  screens/<screen>.html
  SOURCE.md        tool, project name or id, date, what was approved, assets not copied
```

- Folder: the one in `CLAUDE.md`, else `design/`. If `design/` is already something else (a code
  module), use `docs/design/` **and** add a line naming it to `CLAUDE.md` in the same commit: later
  sessions look only in `design/` and in the folder `CLAUDE.md` names.
- Copy the files, do not retype them. Show the diff before overwriting an approved file.
- An approved screen loses its `provisional` mark in `SOURCE.md`.
- `SOURCE.md` holds no local URLs or absolute paths: they die with the tool's session.
- Copy fonts and images only when their licence allows it; otherwise list them in `SOURCE.md`.
- On the default branch → create `design/<slug>` first. Commit only the package:
  `design: <what was approved>`. Push or a PR only if asked.

## Phase 6 — Hand over to code

- **Read route**: spawn `v1rus-core:designer` standalone with the Figma link, the stack's pipeline
  profile and the output path `docs/design/<slug>-design-spec.md`; commit the spec on the
  `design/<slug>` branch. `<source>` below is that spec.
- **Other routes**: no spec here, `/feature` makes it from the package. `<source>` is the approved
  screen, e.g. `design/screens/<screen>.html`.

Finish with: what was approved, where it lies and on which branch, what stayed open, and the ready
command `/v1rus-core:feature <description>, design: <source>`. If the branch is not merged, say that
`/feature` must start from it.
