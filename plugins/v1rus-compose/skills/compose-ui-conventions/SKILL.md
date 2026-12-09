---
name: compose-ui-conventions
description: |-
  The checklist a v1rus Compose screen must meet: all screen states and reachable back, accessibility, theme tokens, files and previews, animated state changes, clickability, string resources and locales. Load when writing or reviewing Compose UI.
---

# Compose UI Conventions

The high-frequency miss-list an implementer satisfies up front and a reviewer checks. It pre-empts
the predictable UX and accessibility findings that otherwise surface late or on-device. Not
exhaustive — for a non-trivial screen still run an `expert-reviewer` review with the `product` lens, and prefer reviewing the design
before the code.

## Before writing a screen

- Read 2–3 existing screens end-to-end and match their exact names and calls — `onIntent` vs `onAction`,
  `collectAsState()` vs `collectAsStateWithLifecycle()`, the effect-collection helper, where the
  ViewModel is resolved, the design-system and shared-component modules. Project conventions win over
  every default here.
- Read `${CLAUDE_PLUGIN_ROOT}/references/compose-rules.md` before the first composable: forbidden
  parameter types, `Modifier.Node` over `composed {}`, stability under strong skipping, phase deferral,
  `rememberUpdatedState`, exhaustive `when`, theme tokens, accessibility, previews.

## State collection

- Screen state is `stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), initial)` and the UI
  collects it lifecycle-aware (`collectAsStateWithLifecycle()`); without that pairing the upstream never
  stops. `Eagerly` only for state that is always needed; `Lazily` never stops, wrong for screen state.

## Screen states and navigation

- Every screen handles **loading / empty / error (+retry) / content**; a fetched detail screen also
  handles **not-found**. No state is left as a blank screen.
- **Back navigation must be reachable in ALL states** — including loading and error. Hoist the top
  bar / back affordance **outside** the state `when` / `AnimatedContent`, never only in the content
  branch. A network error must never trap the user with no way out.
- Empty states carry human copy ("No results found"), not emptiness.

## Interactive elements and accessibility

- Tappable icons use **`IconButton`** (or an explicit ≥48 dp touch target) — not a bare `Icon` with
  `Modifier.clickable`, which gives a sub-48 dp target and no ripple.
- Every **interactive** icon or control has a `contentDescription` from a string resource. A purely
  decorative icon next to a text label that already names it may use `contentDescription = null` —
  decide deliberately, do not default to `null` on controls.
- Tint icons from theme tokens, never `Color.White` or a raw colour.

## Theming and text

- Colours, typography and shapes come from the **app theme only** — the project's `AppTheme`-style
  object or Material tokens. **Never `MaterialTheme.colorScheme` / `.typography` / `.shapes` directly
  in feature or design-system consumer code**, and never a hardcoded `Color(0x…)`, including
  status / weekend / semantic colours: add a theme token instead. The single exception is inside the
  design-system module where the Material plumbing is wired up.
- Never render a raw enum or status token (`WaitingForApprove`) to the user — map closed-set values to
  **localised labels** via resources (see Strings below).
- All user-visible text comes from string resources, **including fallbacks and placeholders**. Resolve
  them in the Composable when the source is a non-Composable mapper or ViewModel.

## Lists and performance

- Lazy lists use a **stable `key`** and **`contentType`**; hoist heavy or per-item work out of the item
  lambda; `remember` expensive pure derivations (avatar colour, date/string formatting).
- UI-state and list-item models that are read-only data carriers are `@Immutable`, so Compose can skip
  them. The `compose-performance` skill covers why (`references/stabilizing-compose-types.md`, `references/understanding-stability-inference.md`).
- Avoid **card-in-card** and double elevation; keep one clickable layer per row.

## Consistency

- The same datum renders consistently across surfaces — a type icon on a list row appears in the
  calendar and detail views too.
- Match the project's existing design-system components and patterns rather than inventing a one-off.
  When a component is missing, add it to the design system, not to the feature.

## Files

The rule lives in `${CLAUDE_PLUGIN_ROOT}/rules/compose-files.md` and is injected before any edit under a
feature, design-system, presentation or UI package: **one composable per file, named after it, with at
least one `@Preview`**; `LazyListScope` section groups go in a `*Sections.kt`; `State` / `Intent` /
`Effect` stay together in one `<Feature>ModelUi.kt`. Read the rule directly when reviewing.

## Animation — every state-driven change is animated

An instant swap is a bug, caught in review.

| The change | Use |
|---|---|
| `when (state)` / `if/else` swapping composables | `AnimatedContent` |
| an element entering or leaving the layout | `AnimatedVisibility` |
| a color | `animateColorAsState` |
| a number / size / offset / alpha | `animateFloatAsState` / `animateDpAsState` |
| a container growing with its content | `Modifier.animateContentSize()` |
| several values on one timeline | `updateTransition` + `animate*` |

- Always pass `label =` (it names the animation in the inspector).
- `AnimatedContent` over a data-carrying state needs `contentKey` (e.g. `{ it::class }`), or every data
  update replays the transition.
- Never put a `TextField` inside an `AnimatedContent` branch — swapping it kills focus and the IME. Keep
  the field composed and animate the placeholder with `AnimatedVisibility`.
- Durations come from the design system's animation constants, never a numeric literal; add a constant
  if missing. To hide something, animate alpha or use `AnimatedVisibility`, not a color toward
  "invisible".
- `if (visible) { ModalBottomSheet(...) }` is wrong: a bottom sheet is a navigation destination
  (`compose-navigation-patterns`).

## Clickability

- On a non-rectangular surface, `clip(shape)` comes **before** `clickable`; otherwise the ripple bleeds
  outside the shape. Padding before `clickable` enlarges the touch target, after it shrinks it.
- `combinedClickable` only when long press / double tap is needed.
- `MutableInteractionSource()` always inside `remember { }`. `indication = null` only together with an
  explicit `interactionSource`.
- A shared/reusable clickable component exposes `interactionSource` as a parameter and passes
  `indication = ripple()` explicitly, so callers can observe press state or suppress the ripple.
- Toggle / radio semantics use `Modifier.toggleable` / `Modifier.selectable`; non-`Button` clickables
  declare a `role` (`Role.Button`, `Role.Tab`, …).
- One clickable layer per row; avoid nested clickables.

## Strings and localisation

- Every user-visible string comes from a string resource — labels, `contentDescription`, empty / error /
  placeholder copy **and fallbacks**. A hardcoded user-visible literal is a bug even before
  translations exist. Exempt: API paths, field names, log text, serial names, analytics keys.
- Where `stringResource` is unavailable (ViewModel, mapper), keep the value nullable or structured and
  resolve the resource in the Composable.
- Server text: free-form values (names, notes, server error messages) show verbatim; closed sets
  (status, type, role) map to a localised label (e.g. `toLabelRes()`). When unsure, treat it as a closed
  set.
- Before adding a key, search the resource file for the same value and similar key names; reuse.
  Generic action words go in the global section, feature strings under a `<!-- Feature -->` block.
- Every new key goes into **every active locale file** in the same change, in the same key order.
- Accessor: `R.string.<key>` on Android, `Res.string.<key>` on Compose Multiplatform.

## Related

`compose-screen-architecture` (what the screen receives and emits), `compose-navigation-patterns`
(dialogs and sheets as destinations), `compose-performance` (lazy layouts, deferred reads, strong
skipping).
