---
description: Control a mission (a planned task run one step per fresh session in the background) — status, watch, resume after a blocker, or stop
argument-hint: [status | watch <slug> [--problems-only] | resume <slug> | stop <slug>]
---

Missions are started by `/feature` for long, multi-step work (tier T3). They run in the background
through the `v1rus-mission` runner. Call it as `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/v1rus-mission"` (below: `RUNNER`). Input:
**$ARGUMENTS** (empty means `status`). Speak to the developer in their language (default Russian).

- **`status [slug]`** — run `RUNNER status [slug]` and summarise in a few lines: state, steps done
  of total, the current or blocking step, the last log lines. For a blocked mission read `blocker.md` in
  the task folder and say exactly what is needed.
- **`watch <slug> [--problems-only]`** — attach this session to a running mission: **Watching a mission** below.
- **`resume <slug>`** — `RUNNER status <slug>` first. **Interrupted** (no blocked step; the runner died,
  e.g. a restart, or the mission was stopped): no questions, run `RUNNER run <slug> --detach` and start
  watching it; the runner itself continues the session that was cut off. **Blocked**: read `blocker.md`, confirm with the developer what changed (the blocker was
  resolved, a decision was taken), record that decision in `decisions.md` and commit it, then run
  `RUNNER run <slug> --detach` and start watching it (below). A blocked step is set back to `todo` first: the runner never
  unblocks a step by itself. Edit only that step's `status` in `mission.json` (outside a mission
  session the file is editable) and commit `[<slug>] mission: unblock <step>`.
- **`stop <slug>`** — `RUNNER stop <slug>` interrupts the running session cleanly and the runner
  exits; nothing of the mission keeps running. Uncommitted work of the step stays in the working tree
  and a later `resume` continues that same session. Add `--after-session` to let it finish its step
  first. Without Claude: `kill <runner pid>` (the pid is in `RUNNER status`) does the same. With no runner alive (an interrupted or blocked
  mission) it only marks the mission stopped, so new sessions stop mentioning it. The mission can be
  resumed later.

Never start a second runner for the same mission (the runner refuses; tell the developer it is already
running). Never push or open a PR from here.

## Watching a mission

`RUNNER watch <slug>` blocks until the runner logs something a person should hear (a step done, a
problem, a wait for a usage limit or the network, the end), prints those log lines plus a one-line
`WATCH <kind>: …` summary (steps done, sessions, cost, permission denials) and exits. It keeps a cursor
in `runtime/`, so nothing is reported twice or missed between runs.

- Start it as a **background** shell command (the host wakes this session when it exits); never
  poll it, never sleep in the foreground. Add `--problems-only` when the developer asked not to hear about
  every step (then only problems, waits and the end).
- On each wake, by `WATCH <kind>`:
  - `step` — one line: which step is done, steps done of total, cost so far. Mention permission
    denials only when the count grew, with the denied commands from `failed.md`.
  - `wait` — one line: what it waits for and when it retries; no action.
  - `problem` — read `blocker.md` (blocked) or the last `failed.md` entry, say exactly what is needed;
    offer `/v1rus-core:mission resume <slug>` once it is resolved.
  - `end` — done: summarise `REPORT.md` (what was built, Not verified, what is left for the developer)
    and the pushed branch. Blocked or budget: as `problem`.
- `heartbeat` (only with `--timeout`) — nothing happened for that long; re-arm silently.
- `WATCH next: rearm` → start the same background command again at once. `WATCH next: finished` → stop
  watching. Exit 1 (the runner is gone mid-mission) → say so and offer `resume`.
- `WATCH owned` → another open session already watches this mission: say so in one line and stop.
- The watcher only reads; it never edits the task folder or the branch while the mission runs.
- A new session in the project learns about missions from the SessionStart hook: it starts watching a
  running mission nobody watches, and mentions an interrupted or blocked one once, in one line, without
  asking and without resuming it.
