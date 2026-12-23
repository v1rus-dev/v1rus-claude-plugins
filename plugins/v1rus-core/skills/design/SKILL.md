---
name: design
description: |-
  Brings a finished style or screens from OpenDesign into the repo and orders a missing screen in the existing style. Load for "take the design into the project", "забери дизайн", "draw a screen", or before building a new screen without a design. Not for inventing a visual style.
---

# Design: work inside the style the developer made

The developer creates the visual style in a design tool. You take it from there: never invent or "improve" a
style, never draw a mockup yourself. Figma is read-only.

`OD` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/v1rus-opendesign"`. It finds a local OpenDesign, starts it when it is
down and works without its MCP tools in the session. Exit 5: found but does not start; say so, do not debug it.

**Not found (exit 4).** Never guess a path or search the disk. With the developer present, ask once: where is it
installed, install it now, or do without it?
- a folder → `OD use <folder>`: remembered for this machine;
- install → read OpenDesign's current official instructions, show the source, the folder and the commands, and
  run them only after a yes; then `OD use <folder>`. A packaged app has no such folder: the developer connects it to
  Claude Code from the app itself, then `OD use auto`;
- without it → `OD use none`, and do not ask again (`declined: true` in the output means this was the answer; `OD use auto`
  forgets it).

In a mission or any run without a person: do not ask and do not install, treat it as unavailable.

**The design package** lives in the repo: `design/`, or the folder the project's `CLAUDE.md` names.

```
design/
  DESIGN.md      the rules of the look
  tokens.css     colours, type, spacing, shape as CSS variables
  screens/       one HTML file per screen
  SOURCE.md      tool, project id, date, what is approved and what is provisional
```

## A screen to build: where its design comes from

First row that fits:

| Situation | Do |
|---|---|
| Figma frames or a file in `screens/` | Build from it (`v1rus-core:designer` writes the spec in a pipeline) |
| `requirements.md` has a `Design:` line for the screen | What it says: a source, `compose`, or `order in the approved style` |
| No style at all: no package, no design system or comparable screens in code | Stop: the style comes first, and it is the developer's. In a mission, `blocked` without `--halt` |
| Needs a new token, a new kind of navigation, or a change to an approved screen | Ask; in a mission, `blocked` naming what is missing |
| Ordinary screen (list, form, settings, details) with comparable ones in the product | **Compose** it from existing components, no mockup |
| Anything else | **Order** it |

OpenDesign unavailable → compose, and say so (`ASSUMPTION:` in a pipeline or mission).

## Take a finished design into the repo

1. `OD list` shows the projects, `OD list <project>` its folder and files. Several fit → ask which.
2. The project has no `DESIGN.md` and `tokens.css` → have OpenDesign write them from its approved screens:
   `OD draw --project <id> --brief <file> --expect design/DESIGN.md design/tokens.css --out <temp folder>`, the brief naming
   the screens to extract from and forbidding any change to the look. Show the rules in a few lines and get a yes.
3. Copy with the shell, do not retype: the two style files and the screens the developer calls approved. Fonts and
   images only if their licence allows it. Show the diff before overwriting an approved file.
4. Write `SOURCE.md` without local URLs or absolute paths. `design/` is already something else (a code module) →
   use `docs/design/` and name it in `CLAUDE.md`. Commit on a branch, only the package.

## Order a screen

1. **Style files.** The package. The style lives only in code → write `DESIGN.md` and `tokens.css` from the theme and
   two representative screens into the drafts folder, values copied, nothing added.
2. **Brief** as a file: content, main action, size and platform, every state (populated, loading, error, empty, its
   own). Invented sample content; no secrets, customer data or internal addresses.
3. **Draw**, as a background command with `timeout: 7200000` (minutes of work; the default limit could kill it):

   ```
   OD draw --name "<product> <screen>" --brief <file> --style <style folder> --ref <closest approved screen> \
      --expect screens/<screen>.html --out <drafts folder>
   ```

   Drafts folder: `<task folder>/design-draft` in a pipeline or mission, else a temp folder. `--project <id>`
   instead of `--name` continues an earlier order. Default runtime: the local Claude; another one only when the
   developer or `CLAUDE.md` names it (a cloud runtime may spend credits).
4. Exit 6, or the command was killed → `OD wait <order file>` with the path this `draw` printed; it printed none →
   `draw` again. `ok: false` → the JSON names what is wrong; correct the brief and draw in the same project.

**Accept with the developer present:** show the link (`preview`) or a picture (`OD shot <html> <png>`) and wait for a yes;
their remarks go into the next brief in their words. Then put the screen into `screens/` and `SOURCE.md`, and build.

**Accept without a person** (a mission step, `/feature` after its interview). All of these:
1. `ok: true`, and every state and criterion of the brief is there.
2. `OD shot` of the new screen and of one or two approved ones (not provisional). You look at the new one: nothing
   overlaps, is cut off or empty. No browser → review the HTML and record `not seen rendered`.
3. A fresh `v1rus-core:expert-reviewer`, `lens: product`, gets only `DESIGN.md`, the brief and the PNGs, and answers PASS or
   FAIL: same product? which rule is broken? is the main action clear?

One FAIL → redraw with the reasons. A second → `blocked` with both PNGs in the note. These checks prove the screen
fits the style, not that it is good, so record it for the developer:
- `SOURCE.md`: `<screen> — provisional: accepted by checks on <date>, not by the developer` (no package → the screen stays
  in `design-draft/`);
- `decisions.md` or `requirements.md`: `ASSUMPTION: design of <screen> accepted without the developer — <why>, <paths of
  the screen and PNG> — ask to redraw it`;
- commit the brief, screen and PNG with the step; `REPORT.md` lists every such screen with its PNG.

A provisional screen is a source to build from. Once the developer approves it, remove the mark; if they do not, redraw.
