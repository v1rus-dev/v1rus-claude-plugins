---
name: v1rus-logging
description: |-
  v1rus logging policy for application and library code: the project's own logger only (no println/console.log/print), permanent vs temporary logs, the TEMP-LOG marker that blocks finalize, and what never goes into a log. Load when adding logs, instrumenting a bug, or before finalize.
---

# Logging

Applies to application and library source in any language. Silent for docs, configs, declarative
build scripts, shell scripts (`echo` is their output), generated code, test fixtures, and one-off
CLI scripts whose `print` is the user-facing result.

## Logger — mandatory

All logging goes through the logger the project already uses: detect it first (dependencies,
existing calls, project `CLAUDE.md`). Never `println`, `System.out`, `print()`, `console.log`,
`NSLog`, `fmt.Println`, `println!` for diagnostic or operational output, and never impose a logger
the project does not use. Only a project with no logger at all needs a choice — propose it during
planning (Android: Timber or `android.util.Log`; JVM server: slf4j/KotlinLogging; KMP: Kermit;
Swift: `os.Logger`; Node: the project's pino/winston; Python: `logging`; Go: `slog`; Rust:
`tracing`).

## Permanent logs — write them generously

They are a debugging asset, not noise: system boundaries (HTTP, DB, IPC, file I/O), errors with
full context, key state transitions, non-obvious branch decisions. Levels: `error` failed operation
with its cause; `warn` degraded or fallback path; `info` one line per real lifecycle event;
`debug`/`verbose` internal state, stripped from release. Project conventions win.

Heavy `debug` logging is safe only when release stripping is in place (R8
`-assumenosideeffects` for `Log`/Timber, production log level on servers, `os.Logger` debug
filtering). If it is not, raise it as a separate decision instead of flooding production.

## Temporary logs — `TEMP-LOG`

Instrumenting is a first-class debugging tool: after two failed read-only hypotheses, add logs
instead of guessing further; for flakes, log at suspected race points.

- Every temporary line gets `// TEMP-LOG` (or `# TEMP-LOG`, `/* TEMP-LOG */`) on the line above,
  optionally with the question it answers.
- Remove every one once the root cause is fixed. Keeping one is a deliberate promotion: drop the
  marker, set the level, treat it as permanent.
- **Gate:** before `finalize`, `check` or a PR, `git diff | grep -n TEMP-LOG` (and a repo-wide
  search); any hit blocks.

## Never in a log, any mode

Secrets (passwords, keys, tokens, cookies); PII without need (log a hash or last 4); payment data
(full PAN, CVV, full IBAN); large blobs untruncated (cut with `…[N bytes truncated]`); anything in
the project's compliance scope (GDPR, HIPAA, PCI) without an explicit allowance. `TEMP-LOG` lines
are no exception: they pass through review too.
