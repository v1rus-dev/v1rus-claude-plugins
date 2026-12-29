#!/usr/bin/env python3
"""Hooks for mission step sessions (started by scripts/v1rus-mission). No-op outside a mission.

The runner sets V1RUS_MISSION, V1RUS_MISSION_DIR, V1RUS_MISSION_STEP and V1RUS_MISSION_SESSION on the
`claude -p` process; hooks inherit them. One script handles four events:

- Stop: the session may not end before it recorded an outcome with `"$V1RUS_MISSION_BIN" mark`
  (blocks once; `stop_hook_active` lets it go on the second try, the runner then counts a retry).
- StopFailure: writes the API error type to runtime/failures/<session>.json for the runner.
- SessionStart: the developer's words and the `- Understood:` line of the task, in every session of the mission; on resume / compact
  also the current step or session kind, so the session keeps its bearings.
- PreToolUse (Write/Edit/MultiEdit/Bash): requirements.md is never edited in a mission session;
  mission.json and architecture-plan.md only in a planning session (`plan:<M>`, `replan:<M>`), acceptance.json not in a step; step
  outcomes go through `"$V1RUS_MISSION_BIN" mark`. For Bash only the obvious writes are caught
  (redirection, tee, sed -i, cp/mv onto the file, a script that opens it for writing); the runner
  restores the files after any session that changed them anyway. In a mission of version 3 a session may not run the
  whole suite or the slow tests either: the runner does, once per milestone and at the end.

Outside a mission only SessionStart acts: it tells an ordinary session in the project about missions
that need a person's attention: a running one nobody watches (the session starts watching it), one
whose runner died (one line pointing at resume; never resumed by itself), a blocked or a paused one.
"""

import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

PROTECTED = ("mission.json", "requirements.md", "architecture-plan.md")
PLANNING = ("plan:", "replan:")
CONTRACT = "acceptance.json"                    # a step session never changes how its work is judged
KIND_TEXT = {
    "plan": "Planning session: plan the steps of milestone %s (Planning session in /v1rus-core:mission-step).",
    "replan": "Planning session: revise the plan of milestone %s and consume its open found entries "
              "(Planning session in /v1rus-core:mission-step).",
    "close": "Close session: the light finalize of milestone %s (Close session in /v1rus-core:mission-step).",
}


def load_script(name):
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", name)
    sys.dont_write_bytecode = True
    loader = importlib.machinery.SourceFileLoader(re.sub(r"\W", "_", name), path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def asked(mdir, cwd):
    """What the developer asked and how it was understood, or ""."""
    try:
        words = load_script("request-words.py")
        return words.of_mission(mdir) if words.enabled(cwd or mdir) else ""
    except Exception:                             # a reminder must never stop the work
        return ""


def runs_suite(mdir, command):
    """"suite" or "slow" when the command runs all of it although the runner will, else None. In doubt the command is let through."""
    data = read_json(os.path.join(mdir, "mission.json"))
    if not isinstance(data, dict) or data.get("version") != 3:
        return None
    try:
        module = load_script("test-commands.py")
        return next((k for k in ("suite", "slow") if module.runs_whole(command, data.get(k))), None)
    except Exception:                             # a guard against waste must never stop the work
        return None


def shell_writes(command, name):
    """Whether a shell command visibly writes a file called `name`."""
    n = re.escape(name)
    target = r"[^\s;&|]*%s\b" % n
    return bool(
        re.search(r"(?:(?<![0-9&])>>?|\btee(?:\s+-a)?)\s*['\"]?" + target, command)
        or re.search(r"\b(?:sed|perl)\s+[^\n;&|]*-[a-zA-Z]*i[^\n;&|]*%s\b" % n, command)
        or re.search(r"\b(?:cp|mv|install)\s[^\n;&|]*%s['\"]?\s*(?:$|[;&|\n])" % n, command)
        or re.search(r"open\([^)]*%s['\"]?\s*,\s*(?:mode\s*=\s*)?['\"][wax]\+?b?['\"]" % n, command)
        or re.search(r"%s['\"]?\s*\)?\s*\.write_(?:text|bytes)\(" % n, command)
        or re.search(r"(?:writeFileSync|os\.replace)\([^)]*%s" % n, command))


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


def runner_alive(rt, st):
    """Same check as `v1rus-mission`: the pid is alive and holds runtime/runner.lock (a free lock means the
    runner died and its pid was reused). Without the lock file or flock only the pid is checked."""
    if not pid_alive(st.get("pid")):
        return False
    lock = os.path.join(rt, "runner.lock")
    try:
        import fcntl
    except ImportError:
        return True
    if not os.path.exists(lock):
        return True
    try:
        with open(lock, "a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except OSError:
                return True
            fcntl.flock(f, fcntl.LOCK_UN)
            return False
    except OSError:
        return True


def unit_restarting(st):
    """Same check as `v1rus-mission`: systemd is about to restart the runner's user unit."""
    if not st.get("unit"):
        return False
    try:
        r = subprocess.run(["systemctl", "--user", "is-active", st["unit"]], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.stdout.strip() in ("activating", "reloading")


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
        if not re.fullmatch(r"[A-Za-z0-9][\w.-]{0,80}", slug):
            continue                                       # the name goes into a command: nothing the runner made looks like this
        try:
            line = mission_line(root, tasks, slug, runner, guide)
        except (AttributeError, TypeError, ValueError, OSError):
            continue                                       # a damaged mission does not hide the others
        if line:
            lines.append(line)
    return lines


def plain_word(value):
    """A value of a state file as it may appear in the context: an id, never a sentence."""
    return value if isinstance(value, str) and re.fullmatch(r"[\w.:-]{1,64}", value) else "?"


def mission_line(root, tasks, slug, runner, guide):
    lines = []
    mdir = os.path.join(tasks, slug)
    data = read_json(os.path.join(mdir, "mission.json"))
    st = read_json(os.path.join(mdir, "runtime", "runner.json"))
    if not isinstance(data, dict) or not isinstance(st, dict):
        return None
    if subprocess.run(["git", "-C", root, "ls-files", "--error-unmatch", "--", os.path.join(mdir, "runtime", "runner.json")],
                      capture_output=True).returncode == 0:
        return None                                    # state of a runner comes from this machine, never from the repository
    steps = [s for s in data.get("steps") or [] if s.get("status") != "split"]
    done = sum(1 for s in steps if s.get("status") == "done")
    ms = data.get("milestones") or []
    mdone = sum(1 for x in ms if x.get("status") == "done")
    where = "%s%d/%d steps done, current %s" % ("%d/%d milestones, " % (mdone, len(ms)) if ms else "", done,
                                               len(steps), plain_word(st.get("current", "-")))
    status = st.get("status")
    if status == "running" and (runner_alive(os.path.join(mdir, "runtime"), st) or unit_restarting(st)):
        owner = (read_json(os.path.join(mdir, "runtime", "watch.owner.json")) or {}).get("pid")
        if owner and pid_alive(owner):
            return None                                # an open session (maybe this one) reports on it
        lines.append("v1rus mission `%s` is running (%s) and no session watches it. Start watching now, "
                     "without asking: run `%s watch %s --project \"%s\"` as a background command and follow "
                     "*Watching a mission* in %s. Tell the developer in one line." % (slug, where, runner, slug, root, guide))
    elif status == "running":
        lines.append("v1rus mission `%s` was interrupted: its runner died (%s). Tell the developer once, in "
                     "one line, that it can be continued with `/v1rus-core:mission resume %s` (or dropped with `/v1rus-core:mission stop %s`). Do not ask a question "
                     "and do not resume it yourself." % (slug, where, slug, slug))
    elif status == "blocked":
        lines.append("v1rus mission `%s` is blocked (%s); details in %s. Mention it once, in one line, with "
                     "`/v1rus-core:mission status %s` (`stop %s` drops it); do not act on it unasked." % (
                         slug, where, os.path.join(mdir, "blocker.md"), slug, slug))
    elif status == "paused":
        reason = re.sub(r"[^\w .,:;()/%-]+", " ", str((st.get("pause") or {}).get("reason", "?")))[:120]
        lines.append("v1rus mission `%s` is paused for a look (%s; reason: %s). Mention it once, in one line: "
                     "`/v1rus-core:mission status %s` shows why, `/v1rus-core:mission resume %s` continues it. Do "
                     "not act on it unasked." % (slug, where, reason, slug, slug))
    return lines[0] if lines else None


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
            "reason": ("Mission session %s has no recorded outcome. Finish its protocol: commit verified work and run "
                       "`\"$V1RUS_MISSION_BIN\" mark %s %s done`, or record `retry` / `blocked` with --note (what you tried, "
                       "what failed, what is needed); a step may also mark `replan` (the plan is wrong) or `split`."
                       % (step, slug, step)),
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
        request = asked(mdir, event.get("cwd"))
        if event.get("source") not in ("resume", "compact"):
            if request:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": request}}))
            return 0
        lines = ["Mission `%s`, session `%s` (session %s). State is in %s." % (slug, step, session, mdir)]
        if request:
            lines.append(request)
        kind, _, ref = step.partition(":")
        if step == "final":
            lines.append("Final session: verify the whole mission (Final session in /v1rus-core:mission-step).")
        elif kind in KIND_TEXT and ref:
            lines.append(KIND_TEXT[kind] % ref)
        else:
            try:
                with open(os.path.join(mdir, "mission.json"), encoding="utf-8") as f:
                    data = json.load(f)
                for s in data.get("steps", []):
                    if s.get("id") == step:
                        lines.append("Step: %s (milestone %s). Acceptance: %s. Check: %s.%s" % (
                            s.get("title"), s.get("milestone"), s.get("acceptance"), s.get("build") or s.get("check") or "none",
                            " Tests: %s." % s["tests"] if s.get("tests") else ""))
            except (OSError, ValueError):
                pass
        try:
            with open(os.path.join(mdir, "failed.md"), encoding="utf-8") as f:
                tail = f.read().strip()[-1500:]
            if tail:
                lines.append("Recent failed attempts (do not repeat them):\n" + tail)
        except OSError:
            pass
        lines.append("Finish with the protocol of this session in /v1rus-core:mission-step and `\"$V1RUS_MISSION_BIN\" mark`.")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": "\n".join(lines)}}))
        return 0

    if name == "PreToolUse":
        tool_input = event.get("tool_input") or {}
        protected = ("requirements.md",) if step.startswith(PLANNING) else PROTECTED
        if step != "final" and not step.startswith(PLANNING + ("close:",)):
            protected += (CONTRACT,)
        command = tool_input.get("command") if event.get("tool_name") == "Bash" else None
        path = tool_input.get("file_path") or ""
        if command is None and not path:
            return 0
        full = path and os.path.realpath(path if os.path.isabs(path) else os.path.join(event.get("cwd", ""), path))
        for fn in protected:
            hit = shell_writes(str(command), fn) if command is not None else full == os.path.realpath(os.path.join(mdir, fn))
            if hit:
                print("Mission %s: %s is fixed in this session. Record outcomes with `\"$V1RUS_MISSION_BIN\" mark`: a "
                      "wrong plan is `replan`, a too-big step is `split`, missing work is `done --found`; wrong "
                      "requirements are `blocked` with a note." % (slug, fn), file=sys.stderr)
                return 2
        which = command and runs_suite(mdir, str(command))
        if which:
            print("Mission %s: this runs the whole `%s` of mission.json. The runner runs it itself, %s. Run only the tests this "
                  "session's change can affect, once at the end; after a red one only what failed (*When tests run*, v1rus-workflow skill)." % (
                      slug, which, "once at the end of the milestone and of the mission" if which == "suite" else "once at the end of the mission"),
                  file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
