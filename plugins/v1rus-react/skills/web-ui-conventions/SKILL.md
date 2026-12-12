---
name: web-ui-conventions
description: |-
  Checklist every web screen meets: loading/empty/error-with-retry/not-found states, navigation in every state, semantic elements, accessible names, focus and keyboard, live regions, contrast, images, motion, localized labels. Load before writing or reviewing any page, dialog, list or form UI.
---
# Web UI Conventions

The miss-list an implementer satisfies up front and a reviewer checks. For a non-trivial screen still
run `v1rus-core:expert-reviewer` with lens `product`.

## Screen states and navigation

- Every screen handles **loading / empty / error (+retry) / content**; a fetched detail also
  **not-found**, a guarded one **unauthorised**. No blank state.
- **Navigation is reachable in every state**, loading and error included: header, back link and skip
  link live in the **layout**, outside the state branch (`web-routing`).
- Loading is a **skeleton of the real layout**, not a centred spinner; a background refetch keeps the old
  content with a subtle pending cue.
- Empty states carry human copy and the action that fills them.
- Error states say what failed in human words, offer a working retry, never show the raw message,
  status code or stack.
- A modal, drawer or full-screen error always has a way out: close control, `Escape`, backdrop where apt.
- Applied filters whose controls are off-screen show an **active-filter indicator**.

## Semantics before ARIA

- `button` for actions, `a`/`Link` for navigation, real form controls, `summary`/`details` for
  disclosure. Never `div onClick` (or `role="button"` + `tabIndex` reimplementing one).
- Landmarks (`header`, `nav`, one `main`, `footer`) and one `h1` per page, no skipped heading levels.
- ARIA only where no element expresses it (`aria-expanded`, `aria-current="page"`, `aria-live`,
  labelled `role="dialog"` + `aria-modal`). Wrong ARIA is worse than none.
- Never `aria-hidden` on something focusable; decorative icons are `aria-hidden="true"`.

## Controls

- Every control has an accessible name; icon-only buttons get localized hidden text or `aria-label`,
  never `title` alone.
- Every input has a `label` tied by `htmlFor`/`id`; a placeholder is not a label.
- Touch targets at least 44×44 CSS px, padding included.
- Prefer an enabled control that validates and explains over a silent disabled one.
- Async controls show pending state and block double submit (`web-forms`).

## Keyboard and focus

- Everything mouse-usable is keyboard-usable, tab order follows visual order, no positive `tabIndex`.
- Never remove the focus outline; restyle `:focus-visible` so it is visible on every background.
- A dialog traps focus, is labelled by its title, closes on `Escape`, returns focus to its opener;
  content behind it is inert.
- After client-side navigation move focus to the new page's `h1`/`main` and reset scroll; nothing else
  announces the change.
- A skip link to `main` is the first focusable element.
- Custom widgets (menu, combobox, tabs) follow expected key bindings or use an accessible primitive library.

## Feedback

- Results without navigation (toast, inline save, validation summary, result count) go through a live
  region present before the message (`aria-live="polite"`, `role="alert"` for errors).
- A toast is never the only report of, or way to recover from, a failure.
- Long progress is stated in text, not only animation.

## Visual

- Colour is never the only signal: add an icon, text or shape.
- WCAG AA contrast: 4.5:1 body text, 3:1 large text, control boundaries and focus indicators; check
  disabled, hover and dark variants.
- Layout survives 200% zoom without clipping or horizontal scroll; no fixed heights around text.
- Nothing is reachable by hover alone.
- Images have dimensions (or an aspect-ratio box) and meaningful `alt`; `alt=""` for decorative ones.
- Motion respects `prefers-reduced-motion`; nothing essential is conveyed only by motion.

## Content

- All user-visible text comes from the localisation layer, including empty and error copy,
  placeholders, `alt` and accessible names (`web-localisation`).
- Never render a raw enum or server token (`WAITING_FOR_APPROVE`); map a closed set to a localized
  label. Free-form server text is shown verbatim.
- Dates, numbers, currency via `Intl` with the active locale and time zone.
- Truncated values stay reachable (tooltip, expansion, copy).

## Lists and tables

- Rows keyed by a data id (`${CLAUDE_PLUGIN_ROOT}/rules/react.md`); long lists paginate or virtualise
  (`web-performance`).
- Data tables are real `table`s with `th`/`scope`, an accessible name, `aria-sort` on sortable headers.
- One clickable layer per row: no buttons nested inside a row-level link.

## Consistency

- The same datum renders the same way on every surface.
- Reuse `components/ui` primitives; add a missing one there, not in the feature (`web-styling`).

## Verification

A keyboard-only pass and a zoom/contrast check are part of done. An axe assertion in the component test
catches the mechanical half (`web-testing`); focus order, traps and announcements must be tried.
