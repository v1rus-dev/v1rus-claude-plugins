#!/usr/bin/env python3
"""PreToolUse(Bash) hook: enforce the non-negotiables that are shell-command shaped.

Four rules from the v1rus charter, blocked here instead of merely stated:

1. No `sudo` / root escalation — an agent session has no TTY, the call fails anyway, and
   repeated failures can trip pam_faillock and lock the developer out of their account.
2. No git-hook bypass (`--no-verify`, `commit -n`, `--no-gpg-sign`, `commit.gpgsign=false`,
   `-c core.hooksPath=...`, the same through `git config`, `HUSKY=0` / `SKIP=...` before git,
   removing `.git/hooks`).
3. No plain `--force` push (nor `+branch`) — `--force-with-lease` / `--force-if-includes` only.
4. No commit on a protected branch (main / master / develop) and no push to one, from any branch.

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
PREFIX_OPT_ARG = {"env": {"-u", "-C"}, "nice": {"-n"}, "timeout": {"-s", "-k"}, "xargs": {"-I", "-n", "-P", "-L", "-d", "-a"}}
KEYWORDS = {"if", "then", "else", "elif", "while", "until", "do", "{", "!"}   # a command follows them
OPEN, CLOSE = [("(", None)], [(")", None)]                                     # a subshell in the list of segments
SUBST = re.compile(r"\$\(([^()]*(?:\([^()]*\)[^()]*)*)\)|`([^`]*)`")
PUSH_OPT_ARG = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
BYPASS_WORDS = ("--no-verify", "--no-gpg-sign")
HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
# git options that take the next word as their value
GIT_OPT_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}

MAX_DEPTH = 3
BYPASS = ("git-hook bypass. A failing hook is a root cause to fix, not something to route "
          "around. Investigate the hook failure instead.")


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
            start, (j, buf) = i + 1, (i + 1, [])
            while j < n and command[j] != '"':
                if command[j] == "\\" and j + 1 < n and command[j + 1] in '"\\$`':
                    buf.append(command[j + 1])
                    j += 2
                    continue
                buf.append(command[j])
                j += 1
            cur.append("".join(buf))
            cur_quoted = in_word = True
            for m in SUBST.finditer(command[start:j]) if "$(" in command[start:j] or "`" in command[start:j] else ():
                segs.extend([OPEN] + segments(m.group(1) or m.group(2) or "") + [CLOSE])   # runs, although quoted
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
            if c in "()":
                segs.append(OPEN if c == "(" else CLOSE)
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
            cur.append("$(")                     # what the outer command gets is not known here
            in_word = True
            end_segment()                        # $(cmd): its words form their own command
            segs.append(OPEN)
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
        if not quoted and w in KEYWORDS:
            i += 1
            continue
        base = os.path.basename(w)
        if base in PREFIXES:
            i += 1
            while i < len(words) and words[i][0].startswith("-"):   # wrapper options (timeout 10 is a value)
                i += 2 if words[i][0] in PREFIX_OPT_ARG.get(base, ()) else 1
            while base == "timeout" and i < len(words) and re.match(r"^[\d.]+[smhd]?$", words[i][0]):
                i += 1
            continue
        return i
    return None


# ----------------------------------------------------------------------------- git questions

def git_out(cwd, *args):
    try:
        r = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True, timeout=5)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def resolve(base, path):
    path = os.path.expanduser(path)
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(base, path))


class Walk:
    """Follows the working directory and the pending branch switches through one command."""

    def __init__(self, cwd):
        self.cwd = self.start = self.before = cwd
        self.outer = []                         # directories to return to at the end of a subshell
        self.switched = {}                      # repo toplevel -> branch a checkout earlier in the command set

    def path(self, target):
        """A directory named in the command; one that only the shell can work out counts as the session's own."""
        target = re.sub(r"\$\{?PWD\}?", lambda _: self.cwd, target)
        target = re.sub(r"\$\{?HOME\}?", lambda _: os.path.expanduser("~"), target)
        return self.start if "$" in target or "`" in target else resolve(self.cwd, target)

    def go(self, d):
        self.before, self.cwd = self.cwd, d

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
        if words is OPEN:
            walk.outer.append((walk.cwd, walk.before))
        elif words is CLOSE:
            if walk.outer:
                walk.cwd, walk.before = walk.outer.pop()
        else:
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
        if target is None and any(w == "-" for w, _ in args):
            walk.go(walk.before)
        else:
            walk.go(os.path.expanduser("~") if target is None else walk.path(target))
        return
    if name == "popd":
        walk.go(walk.before)
        return
    if name in ("rm", "mv", "chmod"):
        names = [w for w, q in args if q or not w.startswith("-")]
        hooks = [w for w in (names[:1] if name == "mv" else names) if re.search(r"(^|/)\.git/hooks(/|$)", w)]
        if hooks and (name != "chmod" or any(re.match(r"^[ugoa]*-\w*x", w) or re.match(r"^0?[0246]{3}$", w) for w, _ in args)):
            deny(BYPASS)
    if name != "git":
        return
    skips = [w for w, q in words[:k] if re.match(r"^(HUSKY=0|LEFTHOOK=0|SKIP=.|HUSKY_SKIP_HOOKS=.)", w)]

    # git [global options] <subcommand> [args]
    where, config, i = walk.cwd, [], 0
    while i < len(args):
        w, quoted = args[i]
        if quoted or not w.startswith("-"):
            break
        opt, _, inline = w.partition("=")
        value = inline if inline else (args[i + 1][0] if opt in GIT_OPT_ARG and i + 1 < len(args) else None)
        if opt == "-C" and value is not None:
            where = walk.path(value) if where == walk.cwd or "$" in value else resolve(where, value)
        elif opt == "--work-tree" and value is not None:
            where = walk.path(value)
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
            (sub == "commit" and any(re.match(r"^-[aeiopqsvz]*n", f) for f in flags)) or \
            (skips and sub in ("commit", "push", "merge", "rebase", "cherry-pick")) or (sub == "config" and config_bypass(rest)):
        deny(BYPASS)

    if sub in ("checkout", "switch"):
        record_switch(sub, rest, where, walk)
        return

    is_push, is_commit = sub == "push", sub == "commit"
    if is_push:
        targets, everything = push_targets(rest)
        safe = any(f.startswith(("--force-with-lease", "--force-if-includes")) for f in flags)
        plain_force = any(f == "--force" or re.match(r"^-[a-zA-Z]*f[a-zA-Z]*$", f) for f in flags)
        if plain_force or (not safe and any(t.startswith("+") for t in targets)):
            deny("plain `--force` push. Use `--force-with-lease` (or `--force-if-includes`) alone: with `--force` it checks nothing.")
    if (is_push or is_commit) and "--dry-run" not in flags and not os.environ.get("V1RUS_ALLOW_PROTECTED_BRANCH"):
        if is_push:
            if everything:
                deny("a push of all branches, the protected ones included. Name your own branch.")
            names = [re.sub(r"^refs/heads/", "", t.lstrip("+").rpartition(":")[2]) for t in targets]
            for name in names:
                if name in PROTECTED:
                    deny(f"push to the protected branch '{name}'. Push your own branch; merging is the developer's "
                         "decision. (If this repo genuinely works on its default branch, the developer can set "
                         "V1RUS_ALLOW_PROTECTED_BRANCH=1.)")
            if names and not {"HEAD", "@", ""} & set(names):
                return                          # says where it goes, and that is no protected branch
        branch = walk.branch(where)
        if branch in PROTECTED:
            verb = "push" if is_push else "commit"
            deny(
                f"{verb} from the protected branch '{branch}' (in {where}). Create a feature branch "
                "first. (If this repo genuinely works on its default branch, the developer can set "
                "V1RUS_ALLOW_PROTECTED_BRANCH=1.)"
            )


def push_targets(rest):
    """-> (refspecs of a `git push`, does it push every branch)."""
    names, i = [], 0
    while i < len(rest):
        w, quoted = rest[i]
        if quoted or not w.startswith("-"):
            if not re.match(r"^\d*[<>&]", w):     # 2>&1 and other redirections are no refspec
                names.append(w)
            elif re.match(r"^\d*[<>]+$", w):
                i += 1
        elif w in PUSH_OPT_ARG:
            i += 1
        i += 1
    flags = {w for w, q in rest if not q}
    return names[1:], bool(flags & {"--all", "--mirror", "--branches"}) or ":" in names[1:]


def config_bypass(rest):
    """`git config` that switches the hooks or the signature off."""
    words = [w for w, _ in rest]
    names = [w.lower() for w in words]
    if "core.hookspath" in names:
        after = words[names.index("core.hookspath") + 1:]
        return "--unset" in names or "--unset-all" in names or "unset" in names[:1] or after[:1] in ([""], ["/dev/null"])
    return "commit.gpgsign" in names and names[names.index("commit.gpgsign") + 1:][:1] in (["false"], ["0"], ["no"], ["off"])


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
    if sub == "checkout" and (len(names) > 1 or names[:1] in (["HEAD"], ["@"], ["."])):
        return                                  # checkout <commit> <paths>: files; HEAD: the same branch
    if names and (sub == "switch" or git_out(where, "show-ref", "--verify", "-q", "refs/heads/" + names[0]) is not None):
        walk.switched[top] = names[0]
    elif names and git_out(where, "rev-parse", "--verify", "-q", names[0] + "^{commit}"):
        walk.switched[top] = ""                 # detached HEAD: no branch to protect


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    if not isinstance(data, dict) or data.get("tool_name") != "Bash":
        sys.exit(0)

    command = (data.get("tool_input", {}) or {}).get("command", "")
    if not command or not isinstance(command, str):
        sys.exit(0)

    cwd = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    try:
        check(command, Walk(cwd))
    except Exception as e:                      # an unread command must not slip through as a crash
        deny(f"git-guard could not read this command ({type(e).__name__}). Write it more simply, one step per call.")
    sys.exit(0)


if __name__ == "__main__":
    main()
