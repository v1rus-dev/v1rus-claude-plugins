#!/usr/bin/env python3
"""SessionStart hook: inject the v1rus engineering charter into context.

Plugins cannot ship CLAUDE.md — the plugin reference is explicit that a plugin-root
CLAUDE.md is not loaded as project context, and there is no `rules/` component either.
A SessionStart hook returning `additionalContext` is the supported way to make a
corporate baseline unconditionally present, so that is what this does.

The charter text lives next to this script in charter.md; editing that file is the only
thing needed to change the baseline.

It also keeps agent memory out of git: v1rus agents use `memory: local`
(`.claude/agent-memory-local/`), which Claude Code does not ignore by itself, so the pattern is
added to the repository's own `.git/info/exclude` (local, never committed, any depth).
"""

import json
import os
import subprocess
import sys

MEMORY_PATTERN = "**/.claude/agent-memory-local/"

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


def main() -> None:
    # Consume stdin so the hook never blocks on an unread pipe.
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except Exception:
        event = {}
    exclude_agent_memory(event.get("cwd") or os.getcwd())

    try:
        with open(CHARTER, encoding="utf-8") as handle:
            text = handle.read().strip()
    except OSError as exc:
        # A missing charter must not break the session — report and exit clean.
        print(f"v1rus-core: charter not loaded ({exc})", file=sys.stderr)
        sys.exit(0)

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
