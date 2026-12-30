#!/usr/bin/env python3
"""Keeps the roles of acceptance apart, and reminds of an unfinished task.

- PreToolUse (Bash): `v1rus-accept record` only from the acceptor agent; `answer` and `approve` are the developer's, so the
  harness asks them (denied in a mission session, where nobody is there to ask, and for the acceptor). The report home's
  records are not written by hand (Bash, Write, Edit). A worker's completion report goes to `v1rus-look`, which refuses a plain
  "done" of a medium change that nobody but its author looked at.
- Stop: a task of the current branch whose code is written but which `v1rus-accept finish` has not accepted is named once
  per state of the code; the second stop goes through.
- SessionStart: unfinished tasks of the current branch, one line each.

It catches forgetting and shortcuts, not deliberate evasion. Standard library only; any trouble means: say nothing.
"""

import hashlib
import json
import os
import re
import subprocess
import sys

ACCEPTOR = "v1rus-core:acceptor"
OPTIONS = r"['\"]?\s+(?:--project(?:=|\s+)(?:\"[^\"]*\"|'[^']*'|\$\([^)]*\)|\S+)\s+)*['\"]?(record|answer|approve)\b"
CALL_RX = re.compile(r"v1rus-accept" + OPTIONS)
LOOK_RX = re.compile(r"v1rus-look\b[^;&|\n]*\b(?:record|hook)\b|\$\{?\w*look\w*\}?[^;&|\n]*\srecord\b", re.I)
VAR_RX = re.compile(r"(?:\$\{?\w*accept\w*\}?|(?:^|[;&|(\n])\s*accept)" + OPTIONS, re.I)
ANY_VAR_RX = re.compile(r"\$\{?\w+\}?" + OPTIONS + r"\s+[a-z0-9]")         # A=".../v1rus-accept"; $A answer demo
COPY_RX = re.compile(r"\bcp\s[^;&|\n]*?(\S+)(?=\s*(?:$|[;&|\n]))")           # copying a log out: only the target counts
OWN_RX = re.compile(r"\.claude/reports/[^/\s'\"]+/(?:reviews|runs|contracts)/|\.claude/reports/[^/\s'\"]+/(?:answers|finish|report|evidence)\.json"
                    r"|v1rus/approved\.json|\.git/(?:[^\s'\"]*/)?v1rus-look\b(?!/[^\s'\"/]+\.try\b(?![^\s'\"]*\.\.))|/subagents/agent-[^\s'\"/]*\.(?:jsonl|meta\.json)\b")
WRITES_RX = re.compile(r"\btee\b|\bsed\s+-\w*i|\b(?:cp|mv|rm|install|truncate|dd|ln)\b|\bopen\([^)]*,\s*['\"][wax+]|write_text|writeFile")


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}))


def targets(command):
    """The files a command redirects into; reading a log into a file elsewhere is no harm."""
    plain = re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: "" if ">" in m.group(0) else m.group(0)[1:-1], command)
    return re.findall(r">[>|]?\s*([^\s;&|<>()]+)", plain)


def reports(command, cwd):
    """Whether the command, or a script it runs, may send a completion report; v1rus-look then looks closer."""
    if "worker_done" in command:
        return True
    known = {k: v.strip("'\"") for k, v in re.findall(r"(?:^|[\s;&(])([A-Za-z_]\w*)=('[^']*'|\"[^\"]*\"|[^\s;&|]+)", command)}
    fill = lambda x: re.sub(r"\$\{?(\w+)\}?", lambda m: known.get(m.group(1), m.group(0)), x)
    for path in re.findall(r"(?:\b(?:ba|z|da)?sh|\bsource|(?:^|[;&|\n])\s*\.)\s+(?:-\w+\s+)*['\"]?([^\s'\";&|<>]+)|(?:^|[\s;&|])([^\s'\";&|<>]+\.sh)\b", command):
        folder = cwd
        path = [fill(x) for x in path]
        for step in [""] + re.findall(r"(?:^|[\s;&|(])cd\s+['\"]?([^\s'\";&|)]+)", command):
            folder = os.path.join(folder, os.path.expanduser(fill(step)))
            full = os.path.join(folder, os.path.expanduser(path[0] or path[1]))
            try:
                if os.path.isfile(full) and os.path.getsize(full) < 200000:
                    with open(full, encoding="utf-8", errors="replace") as f:
                        if "worker_done" in f.read():
                            return True
            except (OSError, ValueError):
                pass
    return False


def pre_tool(event):
    tool, data = event.get("tool_name"), event.get("tool_input") or {}
    agent = event.get("agent_type") or ""
    if tool != "Bash":
        if OWN_RX.search(str(data.get("file_path") or "").replace("\\", "/")):
            deny("The records of acceptance and of looks are written by their scripts only.")
        return
    if reports(str(data.get("command") or ""), event.get("cwd") or "."):
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "v1rus-look")
        said = subprocess.run([sys.executable, script, "hook"], input=json.dumps(event), capture_output=True, text=True, encoding="utf-8", timeout=55).stdout
        if said.strip():
            return print(said.strip())
    command = str(data.get("command") or "").replace("\\\n", " ")
    if LOOK_RX.search(command.partition("<<")[0]) and agent != ACCEPTOR:
        return deny("Only the %s agent records a look: the author never judges its own work. See *Medium changes* of the v1rus-core:acceptance skill."
                    % ACCEPTOR)
    if not re.search(r"accept|\.claude/reports|v1rus/approved|v1rus-look|/subagents/", command, re.I):
        return
    hit = None
    if "accept" in command.lower():
        hit = CALL_RX.search(command) or VAR_RX.search(command) or ("v1rus-accept" in command and ANY_VAR_RX.search(command)) or None
    if hit and hit.group(1) == "record":
        if agent != ACCEPTOR:
            deny("Only the %s agent records a judgement: the author never judges its own work. Start it as the v1rus-core:acceptance "
                 "skill says. If it cannot run, the task is blocked." % ACCEPTOR)
    elif hit and (agent or os.environ.get("V1RUS_MISSION")):
        deny("`%s` is the developer's decision. %s" % (hit.group(1), "Mark the session blocked with the exact command for them."
                                                      if os.environ.get("V1RUS_MISSION") else "Leave it to the main session."))
    elif hit:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason":
                          "This records your own decision (%s). Allow it only if you made it." % hit.group(1)}}))
    elif OWN_RX.search(COPY_RX.sub(r"cp \1", command)) and (WRITES_RX.search(command) or
                                     any(OWN_RX.search(t) or "$" in t for t in targets(command))):
        deny("The records of acceptance and of looks are written by their scripts only.")


def unfinished(cwd, known):
    """[(slug, what `finish --check` says, state)] of the current branch's tasks whose code is written."""
    def git(*args):
        r = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else ""
    top, branch = git("rev-parse", "--show-toplevel"), git("rev-parse", "--abbrev-ref", "HEAD")
    project = os.path.realpath(cwd)               # the project may be a subfolder of the repository
    while top and project != os.path.realpath(top) and not os.path.isdir(os.path.join(project, ".claude", "tasks")):
        project = os.path.dirname(project)
    top = project if top else ""
    tasks = os.path.join(top, ".claude", "tasks")
    out = []
    for slug in sorted(os.listdir(tasks)) if top and os.path.isdir(tasks) else []:
        d = os.path.join(tasks, slug)
        if not os.path.isfile(os.path.join(d, "acceptance.json")) or os.path.exists(os.path.join(d, "mission.json")):
            continue                              # an older task has no contract; a mission has its runner
        try:
            with open(os.path.join(d, "STATE.md"), encoding="utf-8") as f:
                state = f.read()
        except OSError:
            continue
        own = re.search(r"^- Branch:\s*`?([^\s`]+)", state, re.M)
        if not own or own.group(1) != branch or not re.search(r"^- \[[xX]\] (?:development|fix-green)\b", state, re.M):
            continue
        if re.search(r"^- Status: blocked", state, re.M):
            continue
        mark = hashlib.sha256((git("rev-parse", "HEAD") + slug).encode()).hexdigest()[:16]
        if "ok-" + mark in known:                 # accepted at this commit: nothing to ask again
            continue
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "v1rus-accept")
        r = subprocess.run([sys.executable, script, "finish", slug, "--check", "--project", top], capture_output=True, text=True, timeout=25)
        if r.returncode in (0, 3):
            known.append("ok-" + mark)
            continue
        out.append((slug, (r.stdout or r.stderr).strip(), mark))
    return out


def stop(event):
    if event.get("stop_hook_active") or os.environ.get("V1RUS_MISSION"):
        return
    common = subprocess.run(["git", "-C", event.get("cwd") or ".", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            capture_output=True, text=True, timeout=5).stdout.strip()
    if not common:
        return
    path = os.path.join(common, "v1rus-accept-said")
    try:
        with open(path, encoding="utf-8") as f:
            said = f.read().split()
    except OSError:
        said = []
    before = list(said)
    new = [u for u in unfinished(event.get("cwd") or os.getcwd(), said) if u[2] not in said]
    said += [u[2] for u in new]
    if said != before:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(said[-50:]) + "\n")
    if not new:
        return
    print(json.dumps({"decision": "block", "reason": "\n\n".join(
        "Task `%s` is not finished yet: %s\nContinue at the missing stage of the v1rus-core:acceptance skill, or write the blocked report "
        "(`v1rus-accept report %s --blocked ...`) when it cannot go on. If you are only waiting for the developer or a background job, say so and stop." % (
            slug, why[:1200], slug) for slug, why, _ in new)}))


def session_start(event):
    if os.environ.get("V1RUS_MISSION") or event.get("source") == "compact":
        return
    lines = ["v1rus task `%s` of this branch has code but is not accepted yet (%s). Mention it once, in one line; `/v1rus-core:feature` or "
             "`/bugfix` with the same task continues it." % (slug, why.splitlines()[1].strip(" -")[:120] if "\n" in why else why[:120])
             for slug, why, _ in unfinished(event.get("cwd") or os.getcwd(), [])]
    if lines:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "\n".join(lines[:3])}}))


def main():
    try:
        event = json.load(sys.stdin)
        {"PreToolUse": pre_tool, "Stop": stop, "SessionStart": session_start}.get(event.get("hook_event_name"), lambda e: None)(event)
    except Exception:
        pass                                      # a reminder must never break a session
    return 0


if __name__ == "__main__":
    sys.exit(main())
