---
name: swiftui-conventions
description: "v1rus rules for SwiftUI screens and components: @Observable state ownership, navigation and sheets, view identity, previews, design tokens and accessibility, with pointers to the deep references. Load before writing or reviewing SwiftUI views."
---

# SwiftUI Conventions

Views, modifiers, navigation, themes, previews and the view-owned `@Observable` model of one screen.
Services, repositories and KMP interop are the `swift-conventions` skill.

Read the relevant reference before the first view — they hold what a model gets wrong by default:

| Topic | Reference |
|---|---|
| `@State` / `@Binding` / `@Observable` / `@Environment` lifecycle traps | `${CLAUDE_PLUGIN_ROOT}/references/swiftui-state.md` |
| `AnyView`, custom modifiers, navigation, sheets, `ForEach` identity, `.task`, view identity, previews | `${CLAUDE_PLUGIN_ROOT}/references/swiftui-patterns.md` |
| `@Observable` granularity, allocations in `body`, image memory, lists | `${CLAUDE_PLUGIN_ROOT}/references/swiftui-performance.md` |
| Tokens, hard bans, accessibility, multi-window, Liquid Glass, Dynamic Type, i18n | `${CLAUDE_PLUGIN_ROOT}/references/swiftui-design-system.md` |
| `Task`, `async`, `@MainActor` inside views | `${CLAUDE_PLUGIN_ROOT}/references/swift-concurrency.md` |

## Before writing

- Read 2–3 existing screens end-to-end and match: MV with `@Observable` vs legacy `ObservableObject`,
  route type and `navigationDestination` placement, theme access (tokens vs Apple defaults), shared UI
  module, string type (`LocalizedStringResource` / `LocalizedStringKey`), preview style, DI
  (`@Environment` keys, `@Dependency`). Project conventions win over the defaults here.
- Check the deployment target before using an API; gate newer ones with `#available`, platform-specific
  UI with `#if os(...)`. SwiftUI changes yearly — verify the current recommended approach (see the
  `v1rus-sources` skill), never a memorised signature.
- A migration brief (UIKit/AppKit → SwiftUI) is ground truth: its tree, theme and components are
  decided; implement, do not redesign.

## Defaults for new code

- A screen owns its model as `@State private var model = FooModel()` with `@MainActor @Observable final
  class FooModel`; never `@StateObject` with `@Observable`.
- The model exposes `private(set)` state covering loading / error / empty / content; every state is
  rendered.
- Reusable views go to the shared UI module, not the feature; never `AnyView` to satisfy a generic —
  use `@ViewBuilder` and generics.
- Every screen gets a `#Preview` per visual state and every shared component at least one, fed by static
  samples on the model type — never a model that performs I/O.

## UI tests

Match the framework the project already uses (XCUITest, ViewInspector or snapshot tests). With no
signal there is no default: ask once which one, and never add a framework without asking.
