# Atlas design brief

Design input for the atlas: a small web app that shows what this harness is, what it provides
and how it changed over time. Engineering (data generator, interactions) is done separately;
this brief asks only for visual direction.

## Ask

First round: **3–4 distinct visual directions** for the "Structure" view (below), each with:

- a palette for light **and** dark theme (layers, accent for guards/gates, text, surfaces);
- type pairing (display + text, Google Fonts or system);
- the overview state and the opened-layer state as static frames;
- one line on motion (how hover and the layer opening should feel).

Directions should differ in style, not only in hue (e.g. technical/blueprint, editorial,
soft/product, bold/graphic). After the developer picks one, a second round refines it.

## Audience and goal

Developers and colleagues who have never seen the harness. In under a minute they should
understand: it is layered, what each layer adds, and that guards and gates hold on every layer.
Modern, minimal, calm; one strong picture per screen; detail appears on demand, never all at once.

## The thing being drawn

A stack of layers, each depending only on the layers below it:

| Layer | Contents (current numbers come from `atlas/generate.py snapshot`) |
|---|---|
| Core | charter, 5 hook scripts, workflow gates, 11 agents, planning skills, missions |
| Languages | kotlin, typescript, go, dotnet, flutter |
| Frameworks | compose (on kotlin), node and react (on typescript) |
| Platforms | android and kmp (on compose), fullstack (on node + react) |
| Project (example) | a project's own CLAUDE.md, rules, skills, agents; can replace plugin rules and skills |

Cross-cutting: **guards and gates** (git-guard, secrets-guard, workflow gates) apply through every
layer and cannot be switched off by a project. Totals today: 12 plugins, 125 skills, 23 agents,
26 path rules.

## Structure view: states to design

1. **Overview**: the whole stack as one object, each layer named with one number.
2. **Hover a layer**: layers above move far away so the hovered one is fully visible; its
   plugins appear on it.
3. **Open a layer**: the layer turns to a flat plan filling the stage, with a card per plugin
   (name, version, counts, parent).
4. **Open a plugin**: a side panel with its skills (name + one-line description), agents,
   commands and path rules (glob list).

Breadcrumbs and Back/Esc return step by step. The current working prototype (geometry and
transitions are fine, the look is not) is a reference for behaviour only.

## Later views (same visual language, not in round one)

How it works (session events and the /feature pipeline), What I can do (task scenarios),
Under the hood (scripts by trigger), History (timeline slider over git), Project fit (pick a
stack or a file path, see what applies).

## Constraints

- Static site (GitHub Pages); works in light and dark, at phone width and in a 720px pane.
- Accessible contrast (WCAG AA), visible focus, motion off under `prefers-reduced-motion`.
- No product logos or brand names in the visuals; the harness name may change, so keep the
  wordmark replaceable.
- Avoid: purple gradients, neon on black, cream + serif + rust, emoji icons.

## Status (2026-12-11): parked

The site is on hold; the data generator stays. What design rounds taught us:

- Rejected: diagram-like boards (isometric stack + pillar + palette strips), schematic or
  document-style pages (architecture docs, node graphs, hand-drawn sketches, plain text),
  busy atmospheric dark pages, generic card-grid landings.
- Liked: one striking central object and almost nothing else on the first screen: a light
  page with one vivid flowing colour form, or a dark page with one big headline and one
  glowing centerpiece; a characterful, unusual style is a maybe.
- Next step if resumed: a showpiece first screen in that spirit, with tidy detail below; the
  showpiece must not depend on exact counts, since the harness is being slimmed down.
