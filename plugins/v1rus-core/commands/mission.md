---
description: Control a mission (a planned task run one step per fresh session in the background) — status, watch, resume after a blocker or a pause, add work the developer asks for, or stop
argument-hint: [status | watch <slug> [--problems-only] | resume <slug> | add <slug> <work> | stop <slug>]
---

Missions are started by `/feature` for long, multi-step work (tier T3). They run in the background
through the `v1rus-mission` runner, milestone by milestone; the mission revises its own plan as work
reveals what it missed (planning sessions), inside the fixed requirements. Call it as `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/v1rus-mission"` (below: `RUNNER`). Input:
**$ARGUMENTS** (empty means `status`). Speak to the developer in their language (default Russian).

**Nobody is there.** Every mission works as if the developer were away until it ends: all questions, access and approvals come before the
start, nothing waits for an answer afterwards. Reversible doubt → decide and log an `ASSUMPTION:`; a step that needs a person is parked and
the independent ones go on; what only a person can judge stands in the report. A "night mission" («ночная миссия», «я спать», «меня не будет») is the same mission, said aloud: the
task runs at T3 whatever its size, `pause_between_milestones` is `false`, a cost cap is set only when the developer names one. Without those words nothing works differently.
Whoever starts a mission says "you can go" only after the runner logged `session 1`: until then the preflight, the approvals and the clean copy may still need the developer.

Where it runs: on Linux with a running user systemd manager `RUNNER run <slug> --detach` starts the
runner as a user service (`v1rus-mission-<slug>-<id>`, shown by `RUNNER status`), so closing or evicting
the session that launched it does not end the mission; systemd restarts it after an abnormal death (killed
by a signal), never after a normal exit (done, blocked, paused, stopped); in that half minute
`RUNNER status` says `restarting`, and `stop` cancels the restart. Without lingering (`loginctl
enable-linger`) logging out of the computer still stops it; the runner says so when it starts. The
launching session's environment is saved to `runtime/runner.env` (owner-only, removed when the runner
exits normally) for it. Elsewhere the runner is only detached
from the terminal and ends with the launching session's cgroup or process tree; `runner.log` says which
way it started. A network outage is checked every minute and the session resumes once it is back; a
request blocked by region or VPN (HTTP 403) blocks the mission instead of waiting.

Several missions share the computer by load (Linux, macOS, Windows). One session with its checks is a turn. The runner
measures the peak memory and the average processor use of its last five turns (`runtime/weight.json`), and a turn
starts when the memory peaks of the missions at work and its own fit into the missions' memory, enough memory and disk
are free, and at most one heavy mission per 16 GB of memory works at once. Heavy means a quarter of the processor or
more on average, the processor time of those turns divided by their length: a build now and then does not make a
mission heavy, a lasting load does, but only once it outweighs the light time in those turns: after long light turns
that can take hours. A mission is also heavy until two turns are measured (again after an update from 6.30, which kept
peaks), and always on macOS, Windows and without a user service, where nothing is measured.
A light mission passes a heavy one that waits, but may take the memory it waits for only three times. Waiting costs
no tokens and wakes no watcher; `runner.log` says `waiting for the computer: <why>`, a desktop notification comes after
half an hour. On Linux as a user service all missions together also have a memory cap (55 % of the memory and 20 % as
swap) and give way when the processor is busy; a build the kernel kills for memory does not end the mission: the check
runs again, the session goes on. `~/.config/v1rus/limits.json` changes the numbers: `{"heavy_missions": 2,
"min_memory_mb": 4096, "min_disk_mb": 1024, "max_memory_mb": 16384, "max_swap_mb": 6144}` (`"max_memory_mb": 0`: no
cap; the next start of any mission sets the caps, also for those already running); `"missions": 4` there caps how many
work at once whatever they weigh. A `v1rus-mission.slice` the person configured in systemd is left alone;
macOS and Windows have the turns only.

History on the branch: after a session that committed, the runner amends its status update into that
session's last commit, with the outcome as a `Mission: <event>` trailer, so a step is one commit, not
two. It never amends a commit another ref holds (a remote-tracking or another local branch, a tag) or
one a person made during a stop. A push straight to a URL leaves no ref to see: push the branch by name.
A separate `[<slug>] mission: …` commit is left where no session commit precedes the event: milestone
start and end, a retry or block without a commit, a rejected plan.

Pushes: the runner pushes the mission branch after every finished milestone, before the next one starts,
and when the mission ends or blocks; never after a single step, never by force. A failed push is logged
(`push failed`), does not stop the mission and is tried again at the next point. `push held` means that the
unpushed commits of the task folder contain something that looks like a secret (the kind, file and commit are
in the log and the notification, never the value); the mission goes on. A false alarm: the developer pushes
the branch once themselves, which releases it. A real one: it must be replaced where it was issued and
removed from the unpushed history while the mission is stopped; tell the developer, do not do it unasked.

What counts as done: the runner trusts no session. After a step it runs the step's build, no tests; the whole `suite` runs once at the end of a milestone and proves its
steps, after the milestone's review only the tests its fixes can affect, and after the final session the whole `suite` and the `slow` tests, once (*When tests run*, `v1rus-workflow` skill; a
mission of format version 2 keeps the `check` of every step and milestone it was planned with). It refuses `done` with files left
uncommitted, needs a passing review receipt to close a milestone, and blocks what fails the same way three times. A task with a contract (`acceptance.json`) is done only when every
acceptance check passed in the runner's own run and an independent acceptor confirmed each criterion; what only a person can judge
is listed in the report as waiting and stops nothing. Before the first session the runner checks that every command is allowed and that a clean copy of the project builds. A command that needs
the developer's approval blocks right there: `v1rus-accept approve <slug>`, then resume. A copy that does not build only moves the checks into the project folder. A check of the contract
that stays red after three repairs does not keep the next milestones from being built; the final session has to settle it. What a blocked step left uncommitted is put
into a named stash (see `blocker.md`), so that the independent steps start clean.

- **`status [slug]`** — run `RUNNER status [slug]` and summarise in a few lines: state, the active
  milestone and its steps done of total, milestones done, cost so far, found work not yet planned, the
  current or blocking session, the last log lines. For a blocked mission read `blocker.md` in the task
  folder and say exactly what is needed; for a paused one, why it paused (below).
- **`watch <slug> [--problems-only]`** — attach this session to a running mission: **Watching a mission** below.
- **`resume <slug>`** — `RUNNER status <slug>` first. **Interrupted** (no blocked step; the runner died,
  e.g. a restart, or the mission was stopped): no questions, run `RUNNER run <slug> --detach` and start
  watching it; the runner itself continues the session that was cut off. **Paused** (nothing is broken;
  the mission waits for a look): say what tripped it and what resuming means, then run it on the
  developer's go:
  - `growth` / `milestones` — the plan grew past twice its size for the second time (the first time the mission goes on and logs a `DECISION:`; sub-steps of a
    split and work the developer added are not counted): show the steps it added
    (`git log -p` of `mission.json` since the pause's milestone started, the `PLAN:` entries in
    `decisions.md`); resuming accepts the plan as it is now;
  - `replans` — a milestone needed more than three plan revisions in a row without a step done (the
    plan does not converge): show `failed.md` and the open found work; resuming allows three more;
  - `killed` — the runner or its session was killed three times in a row on one step without a new commit,
    usually for memory: say what else uses the memory; resuming goes on with the same session;
  - `starved` — a check failed three times because memory or disk ran out, not because of the code: say what to
    free; resuming runs the check again (also when the disk stayed nearly full for an hour);
  - `cost` — the cost cap is reached: resuming needs a higher `budget.cost_usd` in `mission.json`
    (the developer names it; commit `[<slug>] mission: raise cost cap`);
  - `between` — a milestone is done and the mission waits before the next one, as asked in the
    interview. **Blocked**: read `blocker.md`, confirm with the developer what changed (the blocker was
  resolved, a decision was taken), record that decision in `decisions.md` and commit it, then run
  `RUNNER run <slug> --detach` and start watching it (below). Usually the runner already did every
  step that does not depend on the blocked ones (a blocked step is parked, not a stop, unless the
  session marked it `--halt`). Each blocked step the developer resolved is set back to `todo` first:
  the runner never unblocks a step by itself. Edit only that step's `status` in `mission.json` (outside
  a mission session the file is editable) and commit `[<slug>] mission: unblock <step>`. A step left
  `blocked` stays parked: the resumed mission runs what does not depend on it and stops again. A blocked milestone (its
  suite, check or review kept failing) is set back to `active`, never `todo` (its `start` commit must stay).
  A blocked or rejected planning session needs no edit: the runner already put the plan back where it
  started (its work is kept under `refs/v1rus-mission/<slug>/…` and in `git stash list`, as
  `blocker.md` says) and runs it again on resume. Failed-attempt counters start afresh after a block.
- **`add <slug> <what the developer wants>`** — new work the developer asks for during a mission.
  The tree must be quiet: if the runner is alive, `RUNNER stop <slug> --after-session` and wait until
  `RUNNER status` shows it stopped (the session in flight finishes its step). Append a found entry to
  `mission.json`: next free `F<n>` id, `"by": "developer"`, `milestone` (the active one), `"now": true`
  when the rest of the milestone depends on it, `text` (what, why, acceptance, pointers to any audit or
  notes file in the task folder), `"status": "open"`. Record `DECISION: developer added F<n> — <what>`
  in `decisions.md`, run `RUNNER validate <slug>`, commit `[<slug>] mission: add F<n>`, then
  `RUNNER run <slug> --detach` and start watching it. A planning session turns the entry into steps;
  those steps do not count as plan growth.
- **`stop <slug>`** — `RUNNER stop <slug>` interrupts the running session cleanly and the runner
  exits; nothing of the mission keeps running. Uncommitted work of the step stays in the working tree
  and a later `resume` continues that same session. Add `--after-session` to let it finish its step
  first. Without Claude: `kill <runner pid>` or `systemctl --user stop <unit>` (both in `RUNNER status`) does the same. With no runner alive (an interrupted, blocked or paused
  mission) it only marks the mission stopped, so new sessions stop mentioning it. The mission can be
  resumed later.

Never start a second runner for the same mission (the runner refuses; tell the developer it is already
running). Never push or open a PR from here: the runner pushes.

Old files of finished missions go by themselves (`scripts/v1rus-clean`, once a day and after a finished
mission; *Storage* in the `feature-pipeline` skill). An unfinished mission is never cleaned: when one takes
too much space, say which and how much, and delete nothing without the developer's word.

## Watching a mission

`RUNNER watch <slug>` blocks until the runner logs something a person should hear (a step done, a
problem, a wait for a usage limit or the network, the end), prints those log lines plus a one-line
`WATCH <kind>: …` summary (steps done, sessions, cost, permission denials) and exits. It keeps a cursor
in `runtime/`, so nothing is reported twice or missed between runs.

- Start it as a **background** shell command (the host wakes this session when it exits); never
  poll it, never sleep in the foreground. Add `--problems-only` when the developer asked not to hear about
  every step (then only problems, waits and the end).
- On each wake, by `WATCH <kind>`:
  - `step` — one line: what happened (a step done or split, found work, a milestone started, planned,
    closed or done, the plan revised), steps done of total, cost so far. Mention permission denials only when the
    count grew, with the denied commands from `failed.md`.
  - `wait` — one line: what it waits for and when it retries; no action.
  - `problem` — read `blocker.md` (blocked) or the last `failed.md` entry, say exactly what is needed;
    offer `/v1rus-core:mission resume <slug>` once it is resolved. A `step … blocked` line without
    `mission halted` means the step is parked and the mission goes on with the steps that do not need
    it: say so; the fix can be prepared now, the unblock waits until the runner stops.
  - `pause` — the mission waits for a look: say why (as `resume` above) and offer
    `/v1rus-core:mission resume <slug>`.
  - `end` — done: summarise `REPORT.md` (what was built, how the plan changed, Not verified,
    follow-ups, what is left for the developer) and the pushed branch. Blocked or budget: as `problem`.
- `heartbeat` (only with `--timeout`) — nothing happened for that long; re-arm silently.
- `WATCH next: rearm` → start the same background command again at once. `WATCH next: finished` → stop
  watching (after `end` or `pause`). Exit 1 (the runner is gone mid-mission) → say so and offer `resume`.
- `WATCH owned` → another open session already watches this mission: say so in one line and stop.
- The watcher only reads; it never edits the task folder or the branch while the mission runs.
- A new session in the project learns about missions from the SessionStart hook: it starts watching a
  running mission nobody watches, and mentions an interrupted, blocked or paused one once, in one line,
  without asking and without resuming it.
