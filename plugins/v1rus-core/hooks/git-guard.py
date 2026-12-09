#!/usr/bin/env python3
"""PreToolUse(Bash) hook: enforce the non-negotiables that are shell-command shaped.

Four rules from the v1rus charter, blocked here instead of merely stated:

1. No `sudo` / root escalation — an agent session has no TTY, the call fails anyway, and
   repeated failures can trip pam_faillock and lock the developer out of their account.
2. No git-hook bypass (`--no-verify`, `commit -n`, `--no-gpg-sign`, `commit.gpgsign=false`,
   `-c core.hooksPath=...`).
3. No plain `--force` push — `--force-with-lease` / `--force-if-includes` only.
4. No commit or push from a protected branch (main / master / develop).

The command is read as a shell would split it, not searched as text: words inside quotes and
heredoc bodies are data (a note that mentions `git push` is not a push), while `bash -c "..."`,
`eval` and a heredoc fed to a shell are checked as the commands they run. Rule 4 asks git about
the repository the command actually targets: `cd` and `git -C` earlier in the command are
followed from the session's working directory, and a `git checkout -b` / `git switch` earlier in
the same command sets the branch the commit lands on.

Escape hatch for the rare repo that legitimately commits on its default branch (docs, wiki):
set V1RUS_ALLOW_PROTECTED_BRANCH=1 in the environment Claude Code runs in.
"""

import json
import os
import re
import subprocess
import sys

PROTECTED = {"main", "master", "develop", "dev", "development"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
ESCALATE = {"sudo", "doas", "pkexec"}
PREFIXES = {"command", "builtin", "exec", "nohup", "time", "env", "nice", "timeout", "xargs"}
BYPASS_WORDS = ("--no-verify", "--no-gpg-sign")
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
# git options that take the next word as their value
GIT_OPT_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}

MAX_DEPTH = 3


def deny(message: str) -> None:
    print(f"BLOCKED by v1rus-core: {message}", file=sys.stderr)
    sys.exit(2)


# ----------------------------------------------------------------------------- reading the command

def split_heredocs(command: str):
    """-> (command without heredoc bodies, [(line that opened it, body), ...])."""
    lines = command.split("\n")
    out, bodies = [], []
    i = 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        for strip_tabs, _, word in HEREDOC.findall(line):
            body = []
            while i < len(lines):
                candidate = lines[i].lstrip("\t") if strip_tabs else lines[i]
                i += 1
                if candidate == word:
                    break
                body.append(lines[i - 1])
            bodies.append((line, "\n".join(body)))
    return "\n".join(out), bodies


def segments(command: str):
    """Split into simple commands: lists of (word, quoted) in order. Quotes are removed from words;
    `quoted` marks a word that had any quoted part (data, not an option)."""
    segs, words = [], []
    cur, cur_quoted, in_word = [], False, False
    i, n = 0, len(command)

    def end_word():
        nonlocal cur, cur_quoted, in_word
        if in_word:
            words.append(("".join(cur), cur_quoted))
        cur, cur_quoted, in_word = [], False, False

    def end_segment():
        nonlocal words
        end_word()
        if words:
            segs.append(words)
        words = []

    while i < n:
        c = command[i]
        if c == "\\" and i + 1 < n:
            if command[i + 1] != "\n":
                cur.append(command[i + 1])
                in_word = True
            i += 2
            continue
        if c == "'":
            j = command.find("'", i + 1)
            j = n if j < 0 else j
            cur.append(command[i + 1:j])
            cur_quoted = in_word = True
            i = j + 1
            continue
        if c == '"':
            j, buf = i + 1, []
            while j < n and command[j] != '"':
                if command[j] == "\\" and j + 1 < n and command[j + 1] in '"\\$`':
                    buf.append(command[j + 1])
                    j += 2
                    continue
                buf.append(command[j])
                j += 1
            cur.append("".join(buf))
            cur_quoted = in_word = True
            i = j + 1
            continue
        if c == "#" and not in_word:            # comment to end of line
            j = command.find("\n", i)
            i = n if j < 0 else j
            continue
        if c in " \t":
            end_word()
            i += 1
            continue
        if c in "\n;()" or command.startswith("&&", i) or command.startswith("||", i):
            end_segment()
            i += 2 if command.startswith(("&&", "||"), i) else 1
            continue
        if c == "|":
            end_segment()
            i += 1
            continue
        if c == "&":
            prev = command[i - 1] if i else ""
            nxt = command[i + 1] if i + 1 < n else ""
            if prev in "<>" or nxt == ">":         # 2>&1, &>file: a redirection, not a separator
                cur.append(c)
                in_word = True
            else:
                end_segment()
            i += 1
            continue
        if c == "$" and command.startswith("$(", i):
            end_segment()                        # $(cmd): its words form their own command
            i += 2
            continue
        if c == "`":
            end_segment()
            i += 1
            continue
        cur.append(c)
        in_word = True
        i += 1
    end_segment()
    return segs


def program(words):
    """Index of the command word, skipping VAR=value assignments and wrappers like `env`, `time`."""
    i = 0
    while i < len(words):
        w, quoted = words[i]
        if not quoted and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w):
            i += 1
            continue
        base = os.path.basename(w)
        if base in PREFIXES:
            i += 1
            while i < len(words) and words[i][0].startswith("-"):   # wrapper options (timeout 10 is a value)
                i += 1
            while base == "timeout" and i < len(words) and re.match(r"^[\d.]+[smhd]?$", words[i][0]):
                i += 1
            continue
        return i
    return None


# ----------------------------------------------------------------------------- git questions

def git_out(cwd, *args):
    try:
        r = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def resolve(base, path):
    path = os.path.expanduser(path)
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(base, path))


class Walk:
    """Follows the working directory and the pending branch switches through one command."""

    def __init__(self, cwd):
        self.cwd = cwd
        self.switched = {}                      # repo toplevel -> branch a checkout earlier in the command set

    def toplevel(self, d):
        return git_out(d, "rev-parse", "--show-toplevel") or d

    def branch(self, d):
        top = self.toplevel(d)
        if top in self.switched:
            return self.switched[top]
        return git_out(d, "branch", "--show-current") or ""


def check(command: str, walk: Walk, depth: int = 0) -> None:
    if depth > MAX_DEPTH:
        return
    plain, bodies = split_heredocs(command)
    for opener, body in bodies:
        first = segments(opener)
        for words in first:
            k = program(words)
            if k is not None and os.path.basename(words[k][0]) in SHELLS and "<<" in opener:
                check(body, walk, depth + 1)    # a heredoc fed to a shell is run as commands
                break
    for words in segments(plain):
        check_simple(words, walk, depth)


def check_simple(words, walk: Walk, depth: int) -> None:
    k = program(words)
    if k is None:
        return
    name = os.path.basename(words[k][0])
    args = words[k + 1:]

    if name in ESCALATE:
        deny(
            "root escalation. This session has no TTY for a password prompt, so the call fails "
            "and repeated failures can lock the developer's account. Hand the exact command to "
            "the developer to run in their own terminal, and continue with the rest of the task."
        )
    if name in SHELLS:
        for j, (w, quoted) in enumerate(args):
            if not quoted and re.match(r"^-[a-zA-Z]*c[a-zA-Z]*$", w) and j + 1 < len(args):
                check(args[j + 1][0], walk, depth + 1)
                break
        return
    if name == "eval":
        check(" ".join(w for w, _ in args), walk, depth + 1)
        return
    if name in ("cd", "pushd"):
        target = next((w for w, q in args if q or not w.startswith("-")), None)
        if target is None:
            walk.cwd = os.path.expanduser("~")
        elif target != "-":
            walk.cwd = resolve(walk.cwd, target)
        return
    if name != "git":
        return

    # git [global options] <subcommand> [args]
    where, config, i = walk.cwd, [], 0
    while i < len(args):
        w, quoted = args[i]
        if quoted or not w.startswith("-"):
            break
        opt, _, inline = w.partition("=")
        value = inline if inline else (args[i + 1][0] if opt in GIT_OPT_ARG and i + 1 < len(args) else None)
        if opt == "-C" and value is not None:
            where = resolve(where, value)
        elif opt == "--work-tree" and value is not None:
            where = resolve(walk.cwd, value)
        elif opt == "-c" and value is not None:
            config.append(value)
        i += 1 if inline or opt not in GIT_OPT_ARG else 2
    if i >= len(args):
        return
    sub = args[i][0]
    rest = args[i + 1:]
    flags = [w for w, q in rest if not q]

    if any(re.match(r"^(?:commit\.gpgsign\s*=\s*false|core\.hookspath\s*=)", c, re.I) for c in config) or \
            any(f == b or f.startswith(b + "=") for f in flags for b in BYPASS_WORDS) or \
            (sub == "commit" and any(re.match(r"^-[a-zA-Z]*n[a-zA-Z]*$", f) for f in flags)):
        deny(
            "git-hook bypass. A failing hook is a root cause to fix, not something to route "
            "around. Investigate the hook failure instead."
        )

    if sub in ("checkout", "switch"):
        record_switch(sub, rest, where, walk)
        return

    is_push, is_commit = sub == "push", sub == "commit"
    if is_push:
        safe = any(f.startswith(("--force-with-lease", "--force-if-includes")) for f in flags)
        plain_force = any(f == "--force" or re.match(r"^-[a-zA-Z]*f[a-zA-Z]*$", f) for f in flags)
        if plain_force and not safe:
            deny("plain `--force` push. Use `--force-with-lease` (or `--force-if-includes`).")
    if (is_push or is_commit) and not os.environ.get("V1RUS_ALLOW_PROTECTED_BRANCH"):
        branch = walk.branch(where)
        if branch in PROTECTED:
            verb = "push" if is_push else "commit"
            deny(
                f"{verb} from the protected branch '{branch}' (in {where}). Create a feature branch "
                "first. (If this repo genuinely works on its default branch, the developer can set "
                "V1RUS_ALLOW_PROTECTED_BRANCH=1.)"
            )


def record_switch(sub, rest, where, walk: Walk) -> None:
    """A branch switch earlier in the command: the commit that follows lands on that branch."""
    top = walk.toplevel(where)
    words = [w for w, _ in rest]
    new = {"checkout": ("-b", "-B", "--orphan"), "switch": ("-c", "-C", "--create", "--force-create", "--orphan")}[sub]
    for j, w in enumerate(words):
        if w in new and j + 1 < len(words):
            walk.switched[top] = words[j + 1]
            return
    if "--" in words:
        return                                  # checkout -- <paths>: files, not a branch
    names = [w for w in words if not w.startswith("-")]
    if names and (sub == "switch" or git_out(where, "show-ref", "--verify", "-q", "refs/heads/" + names[0]) is not None):
        walk.switched[top] = names[0]
    elif names and git_out(where, "rev-parse", "--verify", "-q", names[0] + "^{commit}"):
        walk.switched[top] = ""                 # detached HEAD: no branch to protect


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    if data.get("tool_name") != "Bash":
        sys.exit(0)

    command = (data.get("tool_input", {}) or {}).get("command", "")
    if not command:
        sys.exit(0)

    cwd = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    check(command, Walk(cwd))
    sys.exit(0)


if __name__ == "__main__":
    main()
