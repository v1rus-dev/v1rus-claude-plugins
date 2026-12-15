---
paths:
  - "**/*.rs"
manifest: Cargo.toml
manifest-any:
  - '^\s*(clap|argh|lexopt)\s*[.=]'
  - '^\[.*dependencies\.(clap|argh|lexopt)\]'
---

# Rust CLI rules (crates using clap)

- Arguments: `clap` derive (`#[derive(Parser)]`, subcommands as an enum, `ValueEnum` for closed sets);
  no hand-parsed `std::env::args`. Help text on every arg; `--version` from `Cargo.toml`.
- Output channels: stdout carries only the data result (pipeable, stable format, `--json` when a script
  may consume it); diagnostics, progress and logs go to stderr (`tracing-subscriber` writer = stderr).
- Exit codes: `0` success, `1` failure, `2` usage error (clap's own); more codes only if documented in
  `--help`. `main` returns `ExitCode` or `anyhow::Result<()>`; never `std::process::exit` deep inside
  logic (destructors and buffers are skipped).
- Errors to users: one line of what failed and why, the cause chain with `{:#}`; no `Debug` dumps or
  panics for user mistakes.
- Respect `NO_COLOR` and a non-TTY stdout (no colours, no progress bars when piped).
- Logic lives in `lib.rs`, `main.rs` only parses and wires: the library is testable without spawning the
  binary; end-to-end tests drive the binary (`assert_cmd` if the project has it).
- Release builds: the project's channel (`cargo-dist`, `cross`, `cargo-zigbuild`) from its `CLAUDE.md`;
  do not add a release tool as a side effect of a feature.
