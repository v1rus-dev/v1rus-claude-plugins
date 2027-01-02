# v1rus-dev marketplace

Layered Claude Code plugin marketplace: rules, skills, agents and hooks that run in other projects, not application code. Plugins: `v1rus-core`, `v1rus-kotlin`, `v1rus-compose`, `v1rus-kmp`, `v1rus-android`, `v1rus-flutter`, `v1rus-dotnet`, `v1rus-go`, `v1rus-rust`, `v1rus-rust-backend`, `v1rus-rust-android`, `v1rus-rust-embedded`, `v1rus-typescript`, `v1rus-node`, `v1rus-react`, `v1rus-fullstack`. Human overview: `README.md`. Authoring contract: `docs/CONVENTIONS.md`. Doc facts: `docs/PLUGIN-SPEC-NOTES.md`.

## Rules

- Versioning: any change under `plugins/<name>/` MUST bump that plugin's `version` in `.claude-plugin/plugin.json` in the same commit (installs are pinned by version; without a bump `plugin update` silently does nothing). Enforced by pre-commit (`scripts/check-plugins.py --staged`).

  | Change | Bump |
  |---|---|
  | Typo, wording, link fix, no behaviour change | patch |
  | New or changed rule/skill/agent/hook, backward compatible | minor |
  | Removed or renamed skill/agent/rule, changed dependency graph, changed hook contract | major |

  Hook contract = the stdin/stdout protocol and the env a host must set. Adding a hook event or a
  skip condition that needs no action from consumers is minor.

- Layering: a rule lives on the highest layer where it is still true. Dependency graph (from each `plugin.json` `dependencies`): kotlin, flutter, dotnet, go, rust, typescript -> core; compose -> kotlin; kmp, android -> compose; node, react -> typescript; fullstack -> node + react; rust-backend, rust-embedded -> rust; rust-android -> rust + android. Kotlin-only -> kotlin; true for any Kotlin UI -> compose; Android-only -> android; true for any Rust crate -> rust, only for one crate profile -> that rust-* layer (scoped per crate with `manifest:` frontmatter); TypeScript on backend and web alike -> typescript; language-agnostic -> core. Never duplicate a rule across layers.
- Hooks: every plugin ships an identical `hooks/path-rules.py` and a `hooks/hooks.json` wiring it (PreToolUse on Write/Edit/MultiEdit and writing Bash commands, PreCompact reset, SessionStart report of project rules/skills that replace the plugin's). `v1rus-core` also ships `inject-charter.py` + `charter.md` (SessionStart; also keeps `memory: local` agent memory out of git), `git-guard.py`, `secrets-guard.py`, `mission-hooks.py` (mission step sessions; in ordinary sessions it reports this project's missions at SessionStart) the runner `scripts/v1rus-mission`, `scripts/test-commands.py` (tells a test run from a build for any stack; shared by the runner, `v1rus-accept` and `mission-hooks.py`; which tests are written and when they run is defined only in the `v1rus-workflow` skill), `accept-guard.py` + `scripts/v1rus-accept` (acceptance: only the `acceptor` agent records judgements; names an unfinished task at Stop), `scripts/request-words.py` (the developer's words and the promises «Беру в работу», read from the session's log; shared by the charter hook, `v1rus-look`, `v1rus-accept` and `mission-hooks.py`), `scripts/v1rus-look` (measures what a session changed; a medium change needs one look by the `acceptor` or `reviewer` before the agent stops, and before a worker's `worker_done` report, which `accept-guard.py` hands to it; SubagentStart notes the code a reviewer starts on), `scripts/heavy-mode.py` (where the developer's switch `agents-load` is installed: a PreToolUse hook puts heavy shell commands under it with the right number of jobs, the runner and `v1rus-accept` only take its number of jobs), `scripts/v1rus-clean` (removes old files of finished missions and reports; SessionStart, at most daily) and `scripts/v1rus-opendesign` (starts a local OpenDesign and orders screens). `v1rus-android` also ships `scripts/v1rus-emulator-clean` (SessionStart: removes what killed emulators left in /tmp; `install` makes it a user service). `v1rus-rust` also ships `cargo-hooks.py` (crate-profile report, clippy + tests Stop gate, nothing after an edit; `PROFILES` there is the single source of the crate markers that rules copy, kept in sync by `tests/test_cargo_hooks.py`) and `.lsp.json` (rust-analyzer). When `path-rules.py` changes, copy it to all plugins. `path-rules.py` does not expand `{a,b}` braces in `paths:` globs: one glob per line.
- No secrets, tokens, internal hostnames or customer data in any file.
- Never pin external package versions in docs/rules; say how to look them up.
- Never reference a skill/agent that no longer exists; renaming or removing one is a major bump and requires fixing references in dependent layers in the same commit.
- Work on feature branches; no direct commits to main. Never bypass hooks (`--no-verify`).

## Commands

```
git config core.hooksPath .githooks                      # once per clone
claude plugin validate . --strict                        # marketplace + every plugin entry
for p in plugins/*; do claude plugin validate $p --strict; done
python3 scripts/check-plugins.py --all                   # also: --staged | --base <ref>
python3 -m unittest discover -s tests                    # checker tests
```

Test hooks by piping events (set the env the host would set):

```
export CLAUDE_PLUGIN_ROOT=$PWD/plugins/v1rus-kotlin CLAUDE_PLUGIN_DATA=/tmp/v1rus-data
echo '{"session_id":"s","cwd":"/proj","tool_name":"Edit","tool_input":{"file_path":"/proj/A.kt"}}' | python3 plugins/v1rus-kotlin/hooks/path-rules.py
echo '{}' | python3 plugins/v1rus-core/hooks/inject-charter.py
echo '{"tool_name":"Bash","tool_input":{"command":"sudo ls"}}' | python3 plugins/v1rus-core/hooks/git-guard.py
```

A rule is injected once per session, so a repeated run with the same `session_id` prints nothing; change the id or clear `$CLAUDE_PLUGIN_DATA/injected/<session_id>/`. Empty stdout + exit 0 means "nothing to inject".
Live trial: `claude --plugin-dir plugins/v1rus-core --plugin-dir plugins/v1rus-kotlin`.

## Quiet failures

- Agent frontmatter: a multi-line `description` must be a block scalar (`|-`); otherwise YAML breaks and the agent loads with empty metadata. Check with `claude plugin details <plugin>@v1rus-dev`.
- A skill `description` is the invocation trigger, not an annotation; `name` must equal the directory name.
- Component directories (`skills/`, `agents/`, `commands/`, `hooks/hooks.json`) are defaults: do not list them in `plugin.json`.
- Product-specific facts (module names, type names, build tasks) are read from the target project's CLAUDE.md, not stored in plugins.
