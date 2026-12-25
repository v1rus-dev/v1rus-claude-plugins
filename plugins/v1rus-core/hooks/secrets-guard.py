#!/usr/bin/env python3
"""PreToolUse hook: programmatic backstop against touching secrets and exfiltrating them.

Deliberately overlaps whatever `permissions.deny` a project configures. settings.json is the
declarative gate; this hook is the backstop and the only layer that also screens Bash
commands. Do not "dedupe" by dropping either side.

A Bash command is read as a shell would split it (git-guard's reader): a commit message or a file
written by a heredoc may mention anything. Running a program with `source .env` stays allowed, it is
how apps are started; printing, copying out and committing the file is not.

Projects add their own secret files (a service-account json, an auth config) through
`permissions.deny` in the project's `.claude/settings.json` — this hook covers the patterns
that are secrets everywhere.
"""

from __future__ import annotations  # `str | None` on Python 3.9, the macOS system python3

import importlib.util
import json
import os
import re
import sys

BLOCKED_PATHS = [
    r"(^|[/\\])\.env(\.|$)",
    r"(^|[/\\])(\.envrc|\.netrc|\.pgpass|\.git-credentials|keystore\.properties)$",
    r"(^|[/\\])runtime[/\\]runner\.env$",   # v1rus-mission's environment snapshot for its user unit
    r"(^|[/\\])\.git[/\\]",
    r"(^|[/\\])\.ssh[/\\]",
    r"(^|[/\\])\.aws[/\\]",
    r"(^|[/\\])\.gnupg[/\\]",
    r"id_rsa$|id_ed25519$|\.pem$|\.p12$|\.jks$|\.keystore$",
    r"(^|[/\\])secrets[/\\]",
    r"credentials\.json$",
    r"local\.properties$",
    r"(^|[/\\])fastlane[/\\].*[Mm]atch",
    r"google-services\.json$|GoogleService-Info\.plist$",
]
# Written by package managers only; reading a type definition there is ordinary work.
BLOCKED_WRITES = [r"(^|[/\\])node_modules[/\\]"]
# Templates without values, and source code that happens to live in a folder called `secrets`.
HARMLESS = re.compile(r"(^|[/\\])\.env(\.[\w-]+)*\.(example|sample|template|dist)$"
                      r"|[/\\]secrets[/\\](.*[/\\])?[\w.-]+\.(kt|kts|java|swift|ts|tsx|js|jsx|py|go|rs|cs|dart|md)$", re.IGNORECASE)

# What a Bash command must not print, copy out or commit.
SECRET_FILE = re.compile(
    r"(^|[/:])(\.env(\.[\w-]+)*|\.envrc|\.netrc|\.pgpass|\.git-credentials|keystore\.properties|credentials\.json|runner\.env"
    r"|id_(rsa|ed25519|ecdsa|dsa)|[^/]+\.(pem|p12|jks|keystore))$|(^|/)\.aws/credentials$|(^|/)\.gnupg/", re.IGNORECASE)
READERS = {"cat", "bat", "tac", "nl", "head", "tail", "less", "more", "cut", "strings", "xxd", "od", "base64", "sort", "jq", "yq", "diff"}
GREPS = {"grep", "egrep", "fgrep", "rg"}
PATTERN_FIRST = GREPS | {"sed", "awk", "gawk"}     # their first word is a pattern, not a file
RUN_BY = r"(?:(?:env|exec|command)\s+)?(?:(?:ba|z|da|k)?sh|python(?:3(?:\.\d+)?)?|node|perl|ruby)\b"
# curl ... | sh, but not `| python3 -m json.tool`, `| python3 script.py`, `|| sh fallback.sh`
PIPED_TO_SHELL = re.compile(r"\b(?:curl|wget)\b[^\n]{0,1000}?(?<!\|)\|(?!\|)\s*" + RUN_BY
                            + r"(?:\s+-s\b|(?:\s+-(?![mce]\b)\S*)*\s*(?:$|[|;&)\n>]))")
BLOCKED_TEXT = [
    r">\s*/dev/tcp/",
    r"\bgit\b[^|;&]{0,500}\bpush\b[^|;&]{0,500}\bhttps?://[^\s@/]+:[^\s@]+@",
]

_spec = importlib.util.spec_from_file_location(
    "v1rus_git_guard", os.path.join(os.path.dirname(os.path.abspath(__file__)), "git-guard.py"))
shell = importlib.util.module_from_spec(_spec)      # reads a command as a shell would
_spec.loader.exec_module(shell)


def blocked(value: str, patterns: list[str]) -> str | None:
    for pattern in patterns:
        if re.search(pattern, value, re.IGNORECASE):
            return pattern
    return None


def deny(message: str) -> None:
    print(f"BLOCKED by v1rus-core: {message}", file=sys.stderr)
    sys.exit(2)


def secret(word: str) -> bool:
    word = re.sub(r"^[\d&]*[<>]+", "", word)       # >.env
    return bool(SECRET_FILE.search(word)) and not HARMLESS.search(word)


def simple_problem(words) -> str | None:
    """What is wrong with one simple command, or None."""
    k = shell.program(words)
    if k is None:
        return None
    name, args = os.path.basename(words[k][0]), words[k + 1:]
    files = [w for w, quoted in args if quoted or not w.startswith("-")]
    options = [w for w, quoted in args if not quoted and w.startswith("-")]
    if name == "scp":
        return "copies files to another machine"
    if name in GREPS and any(re.match(r"^-[a-zA-Z]*[qclL]", o) or re.match(r"^--(count|quiet)$", o) for o in options):
        return None                               # says that a key is there, not its value
    if name == "sed" and any(re.match(r"^-[a-zA-Z]*i", o) for o in options):
        return None                               # changes the file, prints nothing
    if name in PATTERN_FIRST:
        files = files[1:]
    elif name == "git":
        sub = next((w for w, _ in args if not w.startswith("-")), "")
        return "commits or prints a file with secrets" if sub in ("add", "stage", "show", "cat-file") and any(map(secret, files)) else None
    elif name in ("cp", "mv", "rsync"):
        away = files and re.search(r"^/(tmp|var)\b|:", files[-1])
        return "copies a file with secrets away" if away and any(map(secret, files[:-1])) else None
    elif name not in READERS:
        return None
    return "prints or overwrites a file with secrets" if any(map(secret, files)) else None


def is_shell(words) -> bool:
    k = shell.program(words)
    return k is not None and os.path.basename(words[k][0]) in shell.SHELLS


def bash_problem(command: str, depth: int = 0) -> str | None:
    if depth > shell.MAX_DEPTH:
        return None
    plain, bodies = shell.split_heredocs(command)
    if PIPED_TO_SHELL.search(re.sub(r"'[^']*'|\"[^\"]*\"", "''", plain)):
        return "runs a download nobody has looked at"
    if blocked(plain, BLOCKED_TEXT):
        return "sends data out"
    inner = [body for opener, body in bodies if any(map(is_shell, shell.segments(opener)))]
    for words in shell.segments(plain):
        why = simple_problem(words)
        if why:
            return why
        if is_shell(words):                       # bash -c "..."
            inner += [text for (w, _), (text, _) in zip(words, words[1:]) if re.match(r"^-[a-zA-Z]*c[a-zA-Z]*$", w)][:1]
    return next((why for why in (bash_problem(text, depth + 1) for text in inner) if why), None)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)
    if not isinstance(data, dict):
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
            if HARMLESS.search(path):
                continue
            if blocked(path, BLOCKED_PATHS) or (tool != "Read" and blocked(path, BLOCKED_WRITES)):
                deny(f"access to '{path}' is denied by the v1rus security policy.")

    if tool == "Bash":
        command = tool_input.get("command", "")
        if not command or not isinstance(command, str):
            sys.exit(0)
        try:
            why = bash_problem(command)
        except Exception as e:                    # an unread command must not slip through as a crash
            why = f"could not be read ({type(e).__name__}); write it more simply"
        if why:
            deny(f"this command {why}: {command[:120]}")

    sys.exit(0)


if __name__ == "__main__":
    main()
