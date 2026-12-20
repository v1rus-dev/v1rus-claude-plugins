# v1rus-compose

Everything v1rus holds true for a **Compose application regardless of target**. Compose
Multiplatform and native-Android Jetpack Compose share the same runtime, the same compiler plugin and
the same UI conventions, so they share this layer. Depends on `v1rus-kotlin`, which depends on
`v1rus-core` — installing this one pulls in both.

```
/plugin install v1rus-compose@v1rus-dev
```

Normally you do not install it directly: `v1rus-kmp` and `v1rus-android` both depend on it and pull
it in. Install it on its own only for a Compose project that is neither — a desktop-only or
Compose-for-Web surface.

## What it contains

### Conventions

| Skill | Covers |
|---|---|
| `compose-ui-conventions` | The pre-review checklist: screen states, back navigation in every state, accessibility, theme tokens only, one composable per file, animated state changes, clip-before-clickable and interaction sources, string resources and locales |
| `compose-screen-architecture` | The reference screen: Destination ⇄ Screen ⇄ Part split, the MVI store with State/Intent/Effect in one `ModelUi` file, sections, previews (+ five reference documents) |
| `compose-navigation-patterns` | Typed routes, serializer registration, feature isolation, dialogs and bottom sheets as destinations, result passing |
| `di-koin-conventions` | Initialisation, where a binding goes, constructor injection, `getAll` + `bind` |

### Compose performance and stability

One skill, `compose-performance`: a router plus one reference per topic — stability inference and
strong skipping, recomposition tracing and debugging, lazy-layout optimisation and prefetch, deferred
state reads, effect usage, modifier-chain ordering, `Modifier.Node` migration, subcomposition
pitfalls, `derivedStateOf`, flow collection, baseline profiles, R8 configuration, release-mode
measurement, and CI stability enforcement. Adapted from `skydoves/compose-performance-skills`
(Apache-2.0); see the skill's `NOTICE`.

These are shared deliberately. R8, Baseline Profiles, Macrobenchmark and Layout Inspector all act on
an Android application — and a Compose Multiplatform project ships one too, so none of them is
native-Android-only.

### Path-scoped rules

`rules/compose-files.md` fires on the first edit of any `.kt` file in a session (`**/*.kt`); its
text scopes itself to `@Composable` functions. Directory globs (`feature/`, `ui/`, …) missed modules
named otherwise, such as `shared/design_v2/`. A project that wants it narrower ships its own
`.claude/rules/compose-files.md`, which replaces this one (see "Project overrides" in `v1rus-core`).
Delivered by `hooks/path-rules.py`.

### Agents

This layer ships no agents: Compose code is written by the main session or `v1rus-core:implementer`,
which load the skills above.

`references/compose-rules.md` is the deep material that agent reads, addressed as
`${CLAUDE_PLUGIN_ROOT}/references/compose-rules.md`. Its multiplatform-only addendum is the Compose
Multiplatform UI section of the `v1rus-kmp:kmp-conventions` skill.

## Where the target-specific parts live

This layer never assumes a target. Anything that does belongs one layer up:

| Concern | Layer |
|---|---|
| `commonMain` / `expect` / `actual`, iOS framework boundary, CMP version alignment | `v1rus-kmp` |
| Gradle module graph of an Android app, manifest, `Context` and lifecycle, Room + Ktor-on-OkHttp + DataStore | `v1rus-android` |
| Kotlin style, coroutines, Gradle | `v1rus-kotlin` |
| Gates, review, testing bands, source trust | `v1rus-core` |

A skill here that names a target-specific detail states the condition explicitly ("on a Compose
Multiplatform project, additionally …") rather than assuming one.

## What deliberately stays in the project

A project's **concrete** architecture — exact module paths, the real names of its navigator, store,
theme and result store, its Gradle task names — stays in that project's own `.claude/rules/` and
`CLAUDE.md`. The plugin carries the pattern and the rule; the project carries the names.
