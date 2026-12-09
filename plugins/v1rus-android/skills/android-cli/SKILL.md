---
name: android-cli
description: |-
  Google's `android` CLI and Android API verification: docs search/fetch, bundled migration skills, emulator/SDK, device layout and screenshots, APK deploy. Use before writing or migrating code against Android/androidx/AGP APIs, or to inspect a device or start an emulator.
---

# android CLI and Android API verification

Rules for when it is primary and what never to run automatically: `${CLAUDE_PLUGIN_ROOT}/rules/android-tooling.md`. Command matrix, fallbacks and quirks: `reference/commands.md`.

Prefer `android` over raw `adb`/`sdkmanager`/`avdmanager`/`emulator`; drop to raw tools only when a flag is missing. Use `android layout` (text tree) before screenshots: it is far cheaper. Building the app is the project's Gradle, not this CLI.

## Verifying an Android API

Before writing or migrating code against Android framework, androidx, Compose-on-Android, AGP or SDK APIs, run API truth and guides in parallel:

1. API truth: `ksrc` on the resolved androidx artifact AND `android docs search "<query>"` then `android docs fetch <url>` (the currently recommended form). A disagreement means legacy code or an outdated pinned version: report it.
2. Guides and migrations: `android skills find <keyword>`, then Read the matching `SKILL.md` under `~/.android/cli/skills/` (no install needed) — for migrations, upgrades and narrow areas (Wear, XR, camera, Navigation 3, edge-to-edge, adaptive layouts, R8, Perfetto, XML to Compose, AGP major upgrades). Downgrade a bundled skill last updated over a year ago in an evolving area.
3. If `android` is missing: web search on developer.android.com, then fetch the page.
4. Also apply `v1rus-sources` (trust tiers, pinned versions). Non-Android libraries are `v1rus-sources` alone.

High-staleness here: AGP 8+/9, KSP, Firebase Android BoM, Navigation 3, Room, Hilt, Compose Material3.
