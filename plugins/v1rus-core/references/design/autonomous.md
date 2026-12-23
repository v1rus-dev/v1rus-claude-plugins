# A missing design in a run without a person

For a mission step or a `/feature` run after its interview, when a screen has no approved design. The
developer owns the **style**; inside an approved style a run may order a **screen** and accept it by the
checks below. `OD` = `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/v1rus-opendesign"` (its `--help` lists the commands).

## 1. Decide

Take the first row that fits:

| Situation | Do |
|---|---|
| `requirements.md` has a `Design:` line for this screen | what it says: a source to build from, `compose`, or `order in the approved style` (section 2) |
| The project has no visual style: no design package, no design system or comparable screens in code | **Blocked.** The style is the developer's choice |
| The screen needs a new token, a new kind of navigation, or a change to an approved screen | **Blocked**, naming exactly what is missing |
| Ordinary screen (list, form, settings, details) and the product has comparable ones | **Compose**: `v1rus-core:designer` without a design source. No mockup |
| Anything else | **Order** a screen, section 2 |

Blocked in a mission: `mark … blocked` without `--halt`, so the steps that do not need the design go on;
the note ends with the command to run: `/v1rus-core:design <screen>`. In `/feature`: finish what does not
need the design and report the rest as open.

## 2. Order

1. **Style files.** The package's `DESIGN.md` and `tokens.css`. The style lives only in code → write both
   from the theme and two representative screens into the task folder (`design-draft/`), values copied,
   nothing added; they serve this order and are not the approved package.
2. **Brief** in `design-draft/<screen>.md`: content, main action, size and platform, every state, the
   acceptance criteria it serves. Invented sample content; no secrets, customer data or internal addresses.
3. **Draw**, as a background command with `timeout: 7200000` (it takes minutes, and the default limit could kill it
   before it reports):

   ```
   OD draw --name "<product> <screen>" --brief <brief> --style <style folder> --ref <closest approved screen> \
      --expect screens/<screen>.html --out <task folder>/design-draft
   ```

   It finds OpenDesign, starts it when it is down, waits, copies the file and checks it. It works without
   the OpenDesign MCP tools in the session: do not set `mcp: true` for it. The default runtime is the local
   Claude; pass `--agent` / `--model` only as `CLAUDE.md`, `SOURCE.md` or `requirements.md` name them, and never
   choose a cloud runtime yourself: it may spend credits.
4. Exit 6 (timeout), or the command was killed → `OD wait <order file>` with the path this `draw` printed
   (other `order-*.json` files in the folder are other orders); never a second `draw` for a recorded order. It
   printed none → no run was recorded, `draw` again. Exit 4 or 5 (not installed, cannot start) →
   **Compose** instead and log it as an `ASSUMPTION:`. Never install OpenDesign and do not debug it.

## 3. Accept

All of these, in order:

1. `ok: true` from `draw`: files present and redrawn, no raw colour outside the tokens, nothing remote, style files
   untouched.
2. Every state and every criterion of the brief is in the file.
3. `OD shot` renders the new screen and one or two approved screens to PNG (provisional ones do not count as approved, here and in `--ref`). You look at the new one:
   nothing overlaps, is cut off or empty.
4. A fresh `v1rus-core:expert-reviewer`, `lens: product`, gets only `DESIGN.md`, the brief and the PNGs (new and
   approved, labelled), and answers: does the new screen belong to the same product, which rule of
   `DESIGN.md` does it break, is the main action clear? Verdict PASS or FAIL with reasons. Without a
   comparable approved screen it judges against `DESIGN.md` alone.

FAIL → one more order in the same project (`--project`) with the reasons in the brief. A second FAIL →
Blocked, with both PNGs named in the note. No browser for `shot` → the reviewer reads the HTML, and the
record says `not seen rendered`.

These checks prove that the screen fits the style, not that it is good: the last word stays with the
developer.

## 4. Record

- Copy the screen to the package's `screens/`, and add to the package's `SOURCE.md`: `<screen> — provisional: accepted by checks on <date>, not by the developer`. No package in the repo: the screen stays in `design-draft/` and the
  `ASSUMPTION:` line below names its path.
- `decisions.md` (mission) or `requirements.md`: `ASSUMPTION: design of <screen> accepted without the
  developer — <why it was needed>, <path of the screen and its PNG> — run /v1rus-core:design <screen> to redo`.
- Commit the brief, the screen and its PNG with the step.
- `REPORT.md` lists every such screen with its PNG among the assumptions.
- A provisional screen is a design source like any other for the steps after it. `/v1rus-core:design` makes it
  approved or replaces it.
