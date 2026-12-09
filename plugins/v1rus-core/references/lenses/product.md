# Lens: product

The user's and the product's view: is this the right thing, fully specified, and does it behave
well for the person using it. No code and no implementation detail — describe the problem and the
expected behaviour. Formerly two reviewers (business analysis and UX); apply both halves when the
artifact has both a requirements side and a UI side, otherwise only the half that applies.

## Requirements and scope

- **Completeness.** Implicit requirements the author treats as obvious; what happens when an
  external system is down or slow; who the actors are and what each may do.
- **Consistency.** Requirements that contradict each other or a decision already made in the
  product (read existing specs / ADRs / CLAUDE.md before calling something new).
- **Acceptance criteria.** Each one binary and verifiable (Given/When/Then or an equivalent
  statement) and covering the negative and edge paths, not only the happy path. A criterion that
  cannot be checked is a finding.
- **Scope.** Explicit in / out of scope. Scope creep: the artifact quietly grew beyond the request.
  Too large → propose stages, with an MVP cut argued per item (must / should / could / won't).
- **Blocking questions.** List the questions whose answers are needed before implementation can
  start; give your own recommended answer for each, never just "discuss with the team".
- **Impact.** Effect on cost, time to market and maintainability when the plan makes a trade-off;
  more than two options → compare them in a small table.

## User experience (when there is UI)

- **States per screen.** Loading, empty (with a call to action), error with retry, offline
  (cached data or placeholder, refresh on reconnect), partial data (1 item and 1000), long text,
  RTL if supported, not-found for a fetched detail.
- **Flow integrity.** Cancel, back, and interruption mid-flow; state restoration after process
  death; deep links landing in a valid state; destructive actions confirmed or undoable; every
  action gives feedback and long work shows progress.
- **Accessibility.** Labels for interactive and meaningful elements; touch targets ≥ 48dp (Material)
  / 44pt (HIG); contrast 4.5:1 body, 3:1 large text; information never by colour alone; focus order
  and visible focus for keyboard / switch access.
- **Platform conventions.** Material 3 on Android, HIG on iOS, desktop affordances (hover,
  shortcuts, resizing) — and no mixing of patterns from different platforms in one UI.
- **Adaptive layout.** Phone, tablet, foldable postures, landscape, desktop window; fixed sizes
  where adaptive ones are needed.
- **Consistency with the project.** New UI follows the existing design system: spacing,
  typography, colour tokens, component shapes. A deviation is a finding even if it looks good.

## Severity anchors

- critical — the user is blocked, data can be lost, or a requirement cannot be met / verified as written.
- major — the experience degrades noticeably, or scope / criteria gaps will cause rework.
- minor — an improvement.

Skip areas with nothing to report; a short report for a simple artifact is normal.
