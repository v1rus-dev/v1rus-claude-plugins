#!/usr/bin/env python3
"""Hooks for mission step sessions (started by scripts/v1rus-mission). No-op outside a mission.

The runner sets V1RUS_MISSION, V1RUS_MISSION_DIR, V1RUS_MISSION_STEP and V1RUS_MISSION_SESSION on the
`claude -p` process; hooks inherit them. One script handles four events:

- Stop: the session may not end before it recorded an outcome with `"$V1RUS_MISSION_BIN" mark`
  (blocks once; `stop_hook_active` lets it go on the second try, the runner then counts a retry).
- StopFailure: writes the API error type to runtime/failures/<session>.json for the runner.
- SessionStart (resume / compact): re-injects the current step so the session keeps its bearings.
- PreToolUse (Write/Edit/MultiEdit): mission.json and requirements.md are not edited during a step;
  step status changes go through `"$V1RUS_MISSION_BIN" mark`.

Outside a mission only SessionStart acts: it tells an ordinary session in the project about missions
that need a person's attention: a running one nobody watches (the session starts watching it), one
whose runner died (one line pointing at resume; never resumed by itself) or a blocked one.
"""

import json
import os
import subprocess
import sys
import time

PROTECTED = ("mission.json", "requirements.md")


def pid_alive(pid):
    """Same check as `v1rus-mission`: never os.kill(pid, 0) on Windows, where it terminates the process."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = wintypes.HANDLE
        h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return False
        code = wintypes.DWORD()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def project_missions(cwd):
    """Context lines about this project's missions that need attention, or []."""
    r = subprocess.run(["git", "-C", cwd or ".", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    root = r.stdout.strip() if r.returncode == 0 else (cwd or os.getcwd())
    tasks = os.path.join(root, ".claude", "tasks")
    if not os.path.isdir(tasks):
        return []
    plugin = os.environ.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    runner = '"%s" "%s"' % (sys.executable, os.path.join(plugin, "scripts", "v1rus-mission"))
    guide = os.path.join(plugin, "commands", "mission.md")
    lines = []
    for slug in sorted(os.listdir(tasks)):
        mdir = os.path.join(tasks, slug)
        data = read_json(os.path.join(mdir, "mission.json"))
        st = read_json(os.path.join(mdir, "runtime", "runner.json"))
        if not isinstance(data, dict) or not isinstance(st, dict):
            continue
        steps = data.get("steps") or []
        done = sum(1 for s in steps if s.get("status") == "done")
        where = "%d/%d steps done, current %s" % (done, len(steps), st.get("current", "-"))
        status = st.get("status")
        if status == "running" and pid_alive(st.get("pid")):
            owner = (read_json(os.path.join(mdir, "runtime", "watch.owner.json")) or {}).get("pid")
            if owner and pid_alive(owner):
                continue                                   # an open session (maybe this one) reports on it
            lines.append("v1rus mission `%s` is running (%s) and no session watches it. Start watching now, "
                         "without asking: run `%s watch %s --project \"%s\"` as a background command and follow "
                         "*Watching a mission* in %s. Tell the developer in one line." % (slug, where, runner, slug, root, guide))
        elif status == "running":
            lines.append("v1rus mission `%s` was interrupted: its runner is not running (%s; the computer was "
                         "probably restarted). Tell the developer once, in one line, that it can be continued with "
                         "`/v1rus-core:mission resume %s` (or dropped with `/v1rus-core:mission stop %s`). Do not ask a question "
                         "and do not resume it yourself." % (slug, where, slug, slug))
        elif status == "blocked":
            lines.append("v1rus mission `%s` is blocked (%s); details in %s. Mention it once, in one line, with "
                         "`/v1rus-core:mission status %s` (`stop %s` drops it); do not act on it unasked." % (
                             slug, where, os.path.join(mdir, "blocker.md"), slug, slug))
    return lines


def main():
    slug = os.environ.get("V1RUS_MISSION")
    mdir = os.environ.get("V1RUS_MISSION_DIR")
    session = os.environ.get("V1RUS_MISSION_SESSION")
    step = os.environ.get("V1RUS_MISSION_STEP", "")
    if not (slug and mdir and session):
        try:
            event = json.load(sys.stdin)
        except ValueError:
            return 0
        if event.get("hook_event_name") == "SessionStart":
            lines = project_missions(event.get("cwd"))
            if lines:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                         "additionalContext": "\n".join(lines)}}))
        return 0
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    name = event.get("hook_event_name", "")
    rt = os.path.join(mdir, "runtime")

    if name == "Stop":
        if os.path.exists(os.path.join(rt, "outcomes", "%s.json" % session)) or event.get("stop_hook_active"):
            return 0
        print(json.dumps({
            "decision": "block",
            "reason": ("Mission step %s has no recorded outcome. Finish the step protocol: commit verified work and run "
                       "`\"$V1RUS_MISSION_BIN\" mark %s %s done`, or record `retry` / `blocked` with --note (what you tried, "
                       "what failed, what is needed), or `replan` with --note when the plan itself is wrong." % (step, slug, step)),
        }))
        return 0

    if name == "StopFailure":
        os.makedirs(os.path.join(rt, "failures"), exist_ok=True)
        record = {k: event.get(k) for k in ("error", "error_details", "last_assistant_message", "session_id")}
        record["details"] = str(event.get("error_details") or "")
        record["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(os.path.join(rt, "failures", "%s.json" % session), "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2)
        return 0

    if name == "SessionStart":
        if event.get("source") not in ("resume", "compact"):
            return 0
        lines = ["Mission `%s`, step `%s` (session %s). State is in %s." % (slug, step, session, mdir)]
        try:
            with open(os.path.join(mdir, "mission.json"), encoding="utf-8") as f:
                data = json.load(f)
            for s in data.get("steps", []):
                if s.get("id") == step:
                    lines.append("Step: %s. Acceptance: %s. Check: %s." % (s.get("title"), s.get("acceptance"),
                                                                       s.get("check") or "none"))
        except (OSError, ValueError):
            pass
        try:
            with open(os.path.join(mdir, "failed.md"), encoding="utf-8") as f:
                tail = f.read().strip()[-1500:]
            if tail:
                lines.append("Recent failed attempts (do not repeat them):\n" + tail)
        except OSError:
            pass
        lines.append("Finish with the step protocol of /v1rus-core:mission-step and `\"$V1RUS_MISSION_BIN\" mark`.")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": "\n".join(lines)}}))
        return 0

    if name == "PreToolUse":
        path = (event.get("tool_input") or {}).get("file_path") or ""
        if not path:
            return 0
        full = os.path.realpath(path if os.path.isabs(path) else os.path.join(event.get("cwd", ""), path))
        protected = ("requirements.md",) if step.startswith("replan:") else PROTECTED
        for fn in protected:
            if full == os.path.realpath(os.path.join(mdir, fn)):
                print("Mission %s: %s is fixed during a step. Record outcomes with `\"$V1RUS_MISSION_BIN\" mark`; if the "
                      "plan or the requirements are wrong, mark the step blocked with a note." % (slug, fn),
                      file=sys.stderr)
                return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
