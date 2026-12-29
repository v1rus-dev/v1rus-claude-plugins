#!/usr/bin/env python3
"""SessionStart hook: inject the v1rus engineering charter into context.

Plugins cannot ship CLAUDE.md — the plugin reference is explicit that a plugin-root
CLAUDE.md is not loaded as project context, and there is no `rules/` component either.
A SessionStart hook returning `additionalContext` is the supported way to make a
corporate baseline unconditionally present, so that is what this does.

The charter text lives next to this script in charter.md; editing that file is the only
thing needed to change the baseline.

After a compaction it also repeats the developer's own words and the line in which the agent said how it understood them
(scripts/request-words.py; `"understood": false` turns the line off, its rule in the charter included).

It also keeps agent memory out of git: v1rus agents use `memory: local`
(`.claude/agent-memory-local/`), which Claude Code does not ignore by itself, so the pattern is
added to the repository's own `.git/info/exclude` (local, never committed, any depth).

It also flags a project `.claude/skills/<dir>/` without a `SKILL.md`: Claude Code does not see such
a skill, and nothing else says so. (Which project skills replace a plugin's is reported by each
plugin's own path-rules.py, the only script that can see that plugin's skills.)
"""

import importlib.util
import json
import os
import re
import subprocess
import sys

MEMORY_PATTERN = "**/.claude/agent-memory-local/"

UNDERSTOOD = re.compile(r"<!-- understood -->\n.*?<!-- /understood -->\n", re.S)
CHARTER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "charter.md")


def exclude_agent_memory(cwd: str) -> None:
    """Append MEMORY_PATTERN to <git common dir>/info/exclude once; silent on any failure."""
    try:
        r = subprocess.run(["git", "-C", cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=5)
        if r.returncode:
            return
        path = os.path.join(r.stdout.strip(), "info", "exclude")
        existing = ""
        if os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                existing = handle.read()
        if MEMORY_PATTERN in existing.split("\n"):
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            if existing and not existing.endswith("\n"):
                handle.write("\n")
            handle.write("# v1rus: agent memory stays local\n" + MEMORY_PATTERN + "\n")
    except (OSError, subprocess.SubprocessError):
        pass


def project_roots(cwd: str) -> list[str]:
    """CLAUDE_PROJECT_DIR (or cwd) and its ancestors up to its git root: the same project
    definition as path-rules.py."""
    start = os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or cwd)
    roots, current = [], start
    while True:
        roots.append(current)
        parent = os.path.dirname(current)
        if os.path.exists(os.path.join(current, ".git")) or parent == current:
            break
        current = parent
    if not os.path.exists(os.path.join(roots[-1], ".git")):
        return [start]          # no git root: the project is the start directory alone
    return roots


def undiscoverable_skills(cwd: str) -> list[str]:
    """One line per project skill directory that has no SKILL.md; silent on any failure."""
    lines = []
    try:
        for root in project_roots(cwd):
            skills = os.path.join(root, ".claude", "skills")
            if not os.path.isdir(skills):
                continue
            for name in sorted(n for n in os.listdir(skills) if re.fullmatch(r"[\w. -]{1,64}", n)):
                if os.path.isdir(os.path.join(skills, name)) and not os.path.isfile(os.path.join(skills, name, "SKILL.md")):
                    lines.append(f"v1rus: .claude/skills/{name}/ has no SKILL.md, so it is not loaded as a skill; "
                                 "tell the developer.")
    except OSError:
        return []
    return list(dict.fromkeys(lines))


def request_words():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "request-words.py")
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("request_words", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def understood_line(text: str, event: dict, cwd: str) -> str:
    """The charter without the rule of the understood line where it is off; after a compaction with the request added."""
    try:
        words = request_words()
        if not words.enabled(os.environ.get("CLAUDE_PROJECT_DIR") or cwd):
            return UNDERSTOOD.sub("", text)
        if event.get("source") == "compact" and not os.environ.get("V1RUS_MISSION"):
            text += "\n\n" + words.reminder(event.get("transcript_path"))
    except Exception:  # noqa: BLE001 - a reminder must never cost the session its charter
        pass
    return re.sub(r"<!-- /?understood -->\n", "", text).strip()


def main() -> None:
    # Consume stdin so the hook never blocks on an unread pipe.
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except Exception:
        event = {}
    cwd = event.get("cwd") or os.getcwd()
    exclude_agent_memory(cwd)

    try:
        with open(CHARTER, encoding="utf-8") as handle:
            text = handle.read().strip()
    except OSError as exc:
        # A missing charter must not break the session — report and go on.
        print(f"v1rus-core: charter not loaded ({exc})", file=sys.stderr)
        text = ""

    text = understood_line(text, event, cwd)
    notes = undiscoverable_skills(cwd)
    if notes:
        text = (text + "\n\n" if text else "") + "\n".join(notes)
    if not text:
        sys.exit(0)

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": text,
        }
    }))
    sys.exit(0)


if __name__ == "__main__":
    main()
