#!/usr/bin/env python3
"""PreToolUse hook: programmatic backstop against touching secrets and exfiltrating them.

Deliberately overlaps whatever `permissions.deny` a project configures. settings.json is the
declarative gate; this hook is the backstop and the only layer that also screens Bash
commands. Do not "dedupe" by dropping either side.

Projects add their own secret files (a service-account json, an auth config) through
`permissions.deny` in the project's `.claude/settings.json` — this hook covers the patterns
that are secrets everywhere.
"""

from __future__ import annotations  # `str | None` on Python 3.9, the macOS system python3

import json
import os
import re
import sys

BLOCKED_PATHS = [
    r"(^|[/\\])\.env(\.|$)",
    r"(^|[/\\])runtime[/\\]runner\.env$",   # v1rus-mission's environment snapshot for its user unit
    r"(^|[/\\])\.git[/\\]",
    r"(^|[/\\])node_modules[/\\]",
    r"(^|[/\\])\.ssh[/\\]",
    r"(^|[/\\])\.aws[/\\]",
    r"(^|[/\\])\.gnupg[/\\]",
    r"id_rsa$|id_ed25519$|\.pem$|\.p12$|\.jks$|\.keystore$",
    r"(^|[/\\])secrets[/\\]",
    r"credentials\.json$",
    r"local\.properties$",
    r"(^|[/\\])fastlane[/\\].*[Mm]atch",
    r"google-services\.json$|GoogleService-Info\.plist$",
    # v1rus-testbed instance state: resolved secrets, --var values, compose.env, raw (unredacted)
    # component logs, temporary files. Only the component data under data/ stays open; agents read
    # instances through `v1rus-testbed status`.
    r"(^|[/\\])\.claude[/\\]testbeds[/\\]\.instances[/\\][^/\\]+[/\\](?!data([/\\]|$))",
]

# Grep/Glob read whole directories: the instance directory itself (or .instances) is closed too.
BLOCKED_SEARCH_PATHS = [
    r"(^|[/\\])\.claude[/\\]testbeds[/\\]\.instances([/\\][^/\\]+)?[/\\]?$",
]

BLOCKED_BASH = [
    r"curl\s+.*\|\s*(bash|sh|zsh|python|python3)",
    r"wget\s+.*\|\s*(bash|sh|zsh|python|python3)",
    r"\bcat\b[^|;&]*\.env\b",
    r"\bcp\b[^|;&]*\.env\b[^|;&]*\b(tmp|var|http|ftp)",
    r"\bscp\b",
    r">\s*/dev/tcp/",
    r"\bgit\b[^|;&]*\bpush\b[^|;&]*\bhttps?://[^\s@]+:[^\s@]+@",
    # v1rus-testbed instance state (see BLOCKED_PATHS): `.instances/<id>` itself or anything in it but
    # data/, the whole `testbeds/.instances` directory, and `..` climbing out of an instance's data/.
    r"\.instances[/\\]+[^/\\\s'\";|&]+(?:[/\\](?![/\\]*data(?:[/\\]|[\s'\";|&)]|$))|[\s'\";|&)]|$)",
    r"testbeds[/\\]+\.instances[/\\]*(?:[\s'\";|&)]|$)",
    r"\.instances[/\\][^\s'\";|&]*\.\.",
    # ... and globs that expand to it: `testbeds/.*`, `testbeds/.inst*`, `.inst*/x` anywhere.
    r"testbeds[/\\]+\.[^/\\\s'\";|&]*[*?\[]",
    r"(?:^|[\s'\"/=])\.i(?:n(?:s(?:t(?:a(?:n(?:c(?:e(?:s)?)?)?)?)?)?)?)?[*?\[]",
]

# A recursive read whose root is `.claude` or `.claude/testbeds` walks into `.instances` unless the
# command excludes it (any mention of `.instances` counts: --exclude-dir=.instances, -g '!.instances').
RECURSIVE_READ = re.compile(
    r"(?:^|[\s(`])(?:"
    r"[ef]?grep(?:\s[^|]*?)?\s(?:-[A-Za-z]*[rR][A-Za-z]*|--recursive|--dereference-recursive)(?:\s|$)"
    r"|(?:rg|ag|ack)\s"
    r"|find\s[^|]*\s-(?:exec|execdir|ok|okdir)\s"
    r"|find\s[^|]*\|\s*xargs\s)")
TESTBEDS_ROOT = re.compile(r"(?:^|[\s'\"=])(?:[^\s'\"=]*[/\\])?\.claude(?:[/\\]+testbeds)?[/\\]*(?=[\s'\";|&)]|$)")


def recursive_testbed_read(command: str) -> bool:
    """A recursive grep/rg/find over `.claude` or `.claude/testbeds` without an exclude of `.instances`,
    per command of a `;`/`&&`/`||`/newline list (a pipe stays in one: `find .claude | xargs cat`)."""
    for part in re.split(r"&&|\|\||;|\n", command):
        if RECURSIVE_READ.search(part) and TESTBEDS_ROOT.search(part) and ".instances" not in part.lower():
            return True
    return False


def blocked(value: str, patterns: list[str]) -> str | None:
    for pattern in patterns:
        if re.search(pattern, value, re.IGNORECASE):
            return pattern
    return None


def path_blocked(path: str, patterns: list[str]) -> str | None:
    """The path as given and normalised: `data/../secrets.json` must not slip past a pattern."""
    return blocked(path, patterns) or blocked(os.path.normpath(path), patterns)


def deny(message: str) -> None:
    print(f"BLOCKED by v1rus-core: {message}", file=sys.stderr)
    sys.exit(2)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    tool = data.get("tool_name", "")
    tool_input = data.get("tool_input", {}) or {}

    if tool in ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit"):
        candidates = []
        single = tool_input.get("file_path") or tool_input.get("filePath")
        if single:
            candidates.append(single)
        for edit in tool_input.get("edits", []) or []:
            nested = edit.get("file_path") or edit.get("filePath")
            if nested:
                candidates.append(nested)
        for path in candidates:
            if path_blocked(path, BLOCKED_PATHS):
                deny(f"access to '{path}' is denied by the v1rus security policy.")

    if tool in ("Grep", "Glob"):
        path = tool_input.get("path")
        if isinstance(path, str) and path and path_blocked(path, BLOCKED_PATHS + BLOCKED_SEARCH_PATHS):
            deny(f"searching '{path}' is denied by the v1rus security policy.")

    if tool == "Bash":
        command = tool_input.get("command", "")
        if command and blocked(command, BLOCKED_BASH):
            deny(f"potentially dangerous or exfiltrating command: {command[:120]}")
        if command and recursive_testbed_read(command):
            deny("a recursive search of .claude reaches testbed instance state: exclude .instances "
                 "(grep --exclude-dir=.instances, rg -g '!.instances') or use `v1rus-testbed status`.")

    sys.exit(0)


if __name__ == "__main__":
    main()
