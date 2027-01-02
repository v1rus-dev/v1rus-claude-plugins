#!/usr/bin/env python3
"""Builds, test runs and linters obey the computer's own switch for agents, `agents-load` (Normal / Max).

The switch itself keeps the agents to a few processors in Normal. What it cannot do: undo a `-j 6` written by hand, which leaves Max
without effect, and put heavy commands one after another in Normal. Works only where `agents-load` is installed. As a hook:

- PreToolUse (Bash, Monitor): puts `agents-load heavy --` in front of every heavy command of the line and sets the number of
  jobs written by hand (`-j 6`, `CARGO_BUILD_JOBS=8`) to what the mode allows; 1 stays 1, it is there for a reason.
  `flock <...heavy...> cmd` becomes `agents-load heavy -- cmd`: the same lock twice would wait for itself. Since a heavy command may
  queue in Normal, its time limit becomes the longest one.
- SessionStart: tells the agent, so that the scripts it writes do the same.

What may take the lock itself or live long (a project's script, `make`, `npm run x`, `cargo run`, a line with another `flock`) never
takes the lock: only its number of jobs is set. So do the harness's own checks, whose time limits must not run out in a queue.
V1RUS_HEAVY=0 turns it off. In doubt a command stays as it is.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys

SHELLS = {"sh", "bash", "zsh", "dash"}
KEYWORDS = {"!", "{", "then", "do", "if", "else", "elif", "while", "until", "time", "exec", "command", "builtin"}    # the shell's own: stay in front
WRAPPERS = {"env", "nice", "ionice", "timeout", "gtimeout", "nohup", "stdbuf", "setsid", "xvfb-run", "taskset"}        # programs: go inside
WITH_VALUE = {"nice": {"-n"}, "ionice": {"-c", "-n"}, "timeout": {"-s", "-k"}, "gtimeout": {"-s", "-k"}, "env": {"-u", "-C"},
              "stdbuf": {"-i", "-o", "-e"}, "taskset": {"-c"}, "xargs": {"-n", "-P", "-I", "-L", "-d", "-s", "-a", "-E"}}
FIRST_VALUE = {"-C", "--manifest-path", "--config", "--color", "-Z", "--target-dir"}       # cargo and go, before the verb
PACKAGE = {"npm", "pnpm", "yarn", "bun", "npx", "bunx", "pnpx", "uv", "poetry", "pipenv"}
PACKAGE_VALUE = {"--filter", "-F", "-C", "--dir", "--prefix", "-w", "--workspace", "--cwd", "--project", "--directory", "--package", "-p"}
JOB_VARS = ("CARGO_BUILD_JOBS", "NEXTEST_TEST_THREADS", "RUST_TEST_THREADS", "RAYON_NUM_THREADS", "CMAKE_BUILD_PARALLEL_LEVEL",
            "CTEST_PARALLEL_LEVEL", "GOMAXPROCS", "VITEST_MAX_WORKERS")
SUB = {"cargo": {"build", "b", "check", "c", "clippy", "test", "t", "nextest", "bench", "doc", "d", "rustc", "install", "miri", "llvm-cov",
                 "tarpaulin", "hack", "mutants"},
       "go": {"build", "test", "vet", "install"}, "golangci-lint": {"run"}, "playwright": {"test"}, "flutter": {"build", "test", "analyze"},
       "dotnet": {"build", "test", "publish", "pack", "msbuild"}, "next": {"build"}, "vite": {"build"}}
WHOLE = {"pytest", "py.test", "vitest", "jest", "tsc", "eslint", "ninja", "ctest", "webpack", "cargo-nextest", "cargo-clippy"}
LIMITED = {"make", "gmake", "just", "task", "turbo", "nx", "lerna", "rake", "tox", "nox"}          # run whatever the project wrote
JOB_OPTIONS = {"cargo": "-j --jobs --build-jobs --test-threads", "cargo-nextest": "-j --jobs --build-jobs --test-threads", "go": "-p",
               "golangci-lint": "-j --concurrency", "gradle": "--max-workers", "gradlew": "--max-workers", "mvn": "-T --threads",
               "mvnw": "-T --threads", "mvnd": "-T --threads", "make": "-j --jobs", "gmake": "-j --jobs", "ninja": "-j",
               "cmake": "-j --parallel", "ctest": "-j --parallel", "pytest": "-n --numprocesses", "py.test": "-n --numprocesses",
               "flutter": "-j --concurrency", "jest": "-w --maxWorkers", "vitest": "--maxWorkers --max-workers", "playwright": "-j --workers", "turbo": "--concurrency",
               "nx": "--parallel", "dotnet": "-m -maxcpucount /m /maxcpucount"}
NUMBER = re.compile(r"(['\"]?)(?:(\d+)(?:[C%]|\.\dC)?|auto|logical|\$\(nproc\)|`nproc`)\1$")
RUNS_ON = re.compile(r"(?:run[A-Z]?\w*|\w*Run(?:[A-Z]\w*)?)$")
LONGEST_MS = 600000                # the longest time limit of a Bash call in the foreground
ASKS = {"--version", "-V", "--help", "-h"}


class Unclear(Exception):
    """The line cannot be read for sure: it stays as it is."""


class Word:
    def __init__(self, text, start, end):
        self.start, self.end, self.raw = start, end, text[start:end]
        self.text = re.sub(r"['\"\\]", "", self.raw)


def read_shell(text):
    """The simple commands of a shell text, each a list of Words with their places. Here-documents, comments and redirections are left
    out; what stands in `$(...)` is a command of its own."""
    found = []

    def quoted(i):                                # inside "...", from after the quote
        while i < len(text):
            if text[i] == "\\":
                i += 2
            elif text[i] == '"':
                return i + 1
            elif text.startswith("$(", i):
                i = substitution(i)
            else:
                i += 1
        raise Unclear

    def substitution(i):
        if text.startswith("$((", i):
            end = text.find("))", i)
            if end < 0:
                raise Unclear
            return end + 2
        return commands(i + 2, True)

    def word(i):
        while i < len(text) and text[i] not in " \t\n;&|()<>":
            if text[i] == "\\":
                i += 2
            elif text[i] == "'":
                i = text.find("'", i + 1) + 1
                if not i:
                    raise Unclear
            elif text[i] == '"':
                i = quoted(i + 1)
            elif text.startswith("$(", i):
                i = substitution(i)
            elif text.startswith("${", i):
                i = text.find("}", i) + 1
                if not i:
                    raise Unclear
            else:
                i += 1
        return min(i, len(text))

    def commands(i, nested):
        now, here = [], []

        def close():
            nonlocal now
            if now:
                found.append(now)
            now = []

        while i < len(text):
            c = text[i]
            if c in " \t" or text.startswith("\\\n", i):
                i += 1 if c != "\\" else 2
            elif c == "\n":
                close()
                i += 1
                for dash, mark in here:
                    while True:
                        if i >= len(text):
                            break
                        end = text.find("\n", i)
                        end = len(text) if end < 0 else end
                        line, i = text[i:end], end + 1
                        if (line.lstrip("\t") if dash else line) == mark:
                            break
                here = []
            elif c == "#":
                end = text.find("\n", i)
                i = len(text) if end < 0 else end
            elif c == ")":
                close()
                i += 1
                if nested:
                    return i
            elif c == "(":
                close()
                i = commands(i + 1, True)
            elif re.match(r"\d*(?:&>>?|[<>])", text[i:]):
                op = re.match(r"\d*(?:&>>?|<<<|<<-?|[<>]\(|<>|>>|>\||[<>]&?)", text[i:]).group(0)
                i += len(op)
                if op.endswith("("):              # <(cmd)
                    i = commands(i, True)
                    continue
                while i < len(text) and text[i] in " \t":
                    i += 1
                end = word(i)
                if re.fullmatch(r"\d*<<-?", op):
                    here.append((op.endswith("-"), re.sub(r"['\"\\]", "", text[i:end])))
                i = end
            elif c in ";&|":
                close()
                i += 1
            else:
                end = word(i)
                now.append(Word(text, i, end))
                i = end
        if nested:
            raise Unclear
        close()
        return i

    commands(0, False)
    return found


def base(word):
    return re.sub(r"\.(?:exe|cmd|bat)$", "", word.replace("\\", "/").rsplit("/", 1)[-1])


def skip_options(words, i, valued=()):
    while i < len(words) and words[i].text.startswith("-"):
        i += 2 if words[i].text in valued else 1
    return i


def program(words):
    """-> (where a prefix goes, where the real program stands), both as indexes into `words`."""
    i, front = 0, None
    while i < len(words):
        w = words[i].text
        name = base(w)
        if re.match(r"[A-Za-z_]\w*=", w):
            i += 1
        elif w in KEYWORDS and front is None:
            if w == "command" and i + 1 < len(words) and re.match(r"-\w*[vV]", words[i + 1].text):
                return i, i
            i = skip_options(words, i + 1, {"-a"} if w == "exec" else ())
        elif name == "xargs":                     # it may read what another heavy command writes: the lock goes behind it
            front, i = None, skip_options(words, i + 1, WITH_VALUE[name])
        elif name in WRAPPERS:
            front = i if front is None else front
            i = skip_options(words, i + 1, WITH_VALUE.get(name, ()))
            if name in ("timeout", "gtimeout") or name == "taskset" and "-c" not in [x.text for x in words[front:i]]:
                i += 1
        elif name == "agents-load" and [x.text for x in words[i + 1:i + 2]] == ["heavy"]:
            front = i if front is None else front
            i = skip_options(words, i + 2)
        else:
            break
    return (i if front is None else front), i


def tool_of(words, i):
    """The tool behind a package manager: `pnpm --filter x exec vitest` -> vitest. -> (name, its index)"""
    name = base(words[i].text)
    if name in PACKAGE:
        j = skip_options(words, i + 1, PACKAGE_VALUE)
        verb = words[j].text if j < len(words) else ""
        if name in ("npx", "bunx", "pnpx"):
            return tool_of(words, j) if verb else (name, i)
        if name != "npm" and (base(verb) in WHOLE or base(verb) in ("playwright", "next", "vite")):
            return tool_of(words, j)              # `yarn jest`
        if verb in ("exec", "dlx", "x") or verb == "run" and name in ("uv", "poetry", "pipenv"):
            j = skip_options(words, j + 1, PACKAGE_VALUE)
            return tool_of(words, j) if j < len(words) else (name, i)
    if re.fullmatch(r"python[\d.]*", name) and [w.text for w in words[i + 1:i + 3]] == ["-m", "pytest"]:
        return "pytest", i + 2
    return name, i


def kind(name, words):
    """"heavy": does its work and ends. "limited": may live long or take the lock itself. None: nothing to limit."""
    rest = [w.text for w in words]
    own = rest[:rest.index("--")] if "--" in rest else rest
    plain = [w for w in own if not w.startswith(("-", "+"))]
    if ASKS & set(own) and name not in SHELLS:
        return None
    if name in ("gradle", "gradlew", "mvn", "mvnw", "mvnd"):
        tasks = [w.rsplit(":", 1)[-1] for w in plain]
        if {"-t", "--continuous"} & set(own) and name.startswith("gradle") or any(RUNS_ON.match(t) for t in tasks):
            return "limited"
        return "heavy" if set(tasks) - {"tasks", "projects", "dependencies", "properties", "help", "dependencyInsight"} else None
    if name == "cmake":
        return "heavy" if "--build" in own else None
    if name in SUB:
        if name in ("cargo", "go"):
            j = skip_options(words, 1 if rest[0].startswith("+") else 0, FIRST_VALUE) if rest else 0
            plain = rest[j:j + 1]
        if plain[:1] and plain[0] in SUB[name]:
            return "limited" if {"--watch", "--ui"} & set(own) else "heavy"
        return "limited" if plain[:1] and plain[0] in ("run", "r", "xtask", "make", "watch", "dev") else None
    if name in WHOLE:
        return "limited" if {"--watch", "--watchAll", "--ui", "watch", "dev", "serve"} & set(own) or name == "tsc" and "-w" in own else "heavy"
    if name in PACKAGE:
        return "limited" if plain[:1] and plain[0] not in ("install", "i", "add", "ci", "remove", "sync", "lock", "pip", "list", "why") else None
    if name in SHELLS:
        return "limited" if plain and not any(re.fullmatch(r"-[a-z]*[nc]", w) for w in own) else None
    return "limited" if name in LIMITED or name.endswith(".sh") else None


def job_values(name, words):
    """The places of the numbers of jobs written in a command: [(start, end, number or None)]."""
    out = []
    options = JOB_OPTIONS.get(name, "").split()
    i = 0
    while i < len(words):
        w = words[i]
        if w.text == "--" and name in ("cargo", "cargo-nextest"):
            options = ["--test-threads"]          # the rest goes to the test program or to clippy
        for o in options:
            value = None
            if w.raw == o and i + 1 < len(words) and not (name == "dotnet" or o in ("-w", "--parallel") and not NUMBER.match(words[i + 1].raw)):
                value = (words[i + 1].start, words[i + 1].raw)
            elif re.match(re.escape(o) + r"[=:]", w.raw):
                value = (w.start + len(o) + 1, w.raw[len(o) + 1:])
            elif len(o) == 2 and o[0] == "-" and name != "dotnet" and w.raw.startswith(o) and len(w.raw) > 2:
                value = (w.start + 2, w.raw[2:])
            m = value and NUMBER.match(value[1])
            if m:
                out.append((value[0], value[0] + len(value[1]), int(m.group(2)) if m.group(2) and value[1].strip("'\"").isdigit() else None))
                break
        i += 1
    return out


def everything(text, offset=0, depth=0):
    """All simple commands of a line, those inside `bash -c '...'` too, each with the offset of the text it was read from."""
    out = []
    for words in read_shell(text):
        out.append((offset, words))
        i = program(words)[1]
        if depth < 3 and i < len(words) and base(words[i].text) in SHELLS | {"eval", "flock"}:
            for before, w in zip(words[i:], words[i + 1:]):
                if re.fullmatch(r"(?s)'.+'|\".+\"", w.raw) and re.fullmatch(r"-\w*c|eval", before.text):
                    out += everything(w.raw[1:-1], offset + w.start + 1, depth + 1)
    return out


def own_lock(words, i):
    """`flock <...heavy...> cmd` at words[i] holds the lock `agents-load heavy` takes -> the index of cmd, else None."""
    j = i + 1
    while j < len(words) and words[j].text in ("-x", "-e", "--exclusive", "--verbose"):
        j += 1
    if j + 1 < len(words) and "heavy" in base(words[j].text) and not re.search(r"[$`]", words[j].raw) and not words[j + 1].text.startswith("-"):
        return j + 1
    return None


def timed(found, offset, words, front, i):
    """`timeout 300 bash -c '... cargo test'`: the queue has to come before the clock starts, unless something inside may take the lock."""
    if base(words[i].text) not in SHELLS or not any(base(w.text) in ("timeout", "gtimeout") for w in words[front:i]):
        return False
    kinds = set()
    for place, inner, (_, k) in found:
        if offset + words[i].start < place <= offset + words[-1].end and k < len(inner):
            name, at = tool_of(inner, k)
            kinds.add(kind(name, inner[at + 1:]))
    return "heavy" in kinds and "limited" not in kinds


def lower(pairs, jobs):
    """The job variables that already ask for no more than the mode allows: `RUST_TEST_THREADS=1` is there for a reason."""
    return {k: v for k, v in pairs if k in JOB_VARS and re.fullmatch(r"\d{1,4}", v) and 0 < int(v) <= jobs}


def rewrite(command, jobs, narrow, lock=True, call="agents-load", env=()):
    """-> (the command as the mode wants it, whether it may wait for the lock). `jobs`: what the mode allows, `narrow`: that is not
    all the processors, `env`: the variables it will run with."""
    kept = lower(dict(env).items(), jobs)         # `agents-load heavy` would raise them
    edits, waits = [], False

    def set_jobs(start, end, number):             # `number` None: `auto`, `$(nproc)`, a share
        if number is None or number > 1 and not (narrow and number <= jobs):
            edits.append((start, end, str(jobs)))

    def set_variables(offset, settings):
        for w in settings:
            m = re.fullmatch(r"(?:(?:%s)=['\"]?|MAKEFLAGS=['\"]?-j ?)(\d+|\$\(nproc\))['\"]?" % "|".join(JOB_VARS), w.raw)
            if m:
                set_jobs(offset + w.start + m.start(1), offset + w.start + m.end(1), int(m.group(1)) if m.group(1).isdigit() else None)

    try:
        found = [(offset, words, program(words)) for offset, words in everything(command)]
        locks = [own_lock(words, i) for _, words, (_, i) in found if i < len(words) and base(words[i].text) == "flock"]
        queue = lock and None not in locks        # beside another lock the order of the two is not ours to choose
        for offset, words, (front, i) in found:
            settings = words if i < len(words) and words[i].text in ("export", "declare") else words[:i]
            mine = dict(kept, **lower([w.text.partition("=")[::2] for w in settings], jobs))
            if settings is words or i >= len(words) or base(words[i].text) in SHELLS:
                kept = mine                       # for the commands after it, or inside it
            set_variables(offset, settings)
            if i >= len(words):
                continue
            inside = any(base(w.text) == "agents-load" for w in words[front:i])
            locked = False
            if base(words[i].text) == "flock":
                after = own_lock(words, i)
                locked = after is not None and queue
                if locked:
                    edits.append((offset + words[i].start, offset + words[after].start, ""))
                elif after is None:
                    after = skip_options(words, i + 1, {"-w", "-E", "--timeout", "--wait", "--conflict-exit-code"}) + 1
                words = words[after:]
                front, i = program(words)
                set_variables(offset, words[:i])
                mine.update(lower([w.text.partition("=")[::2] for w in words[:i]], jobs))
                if i >= len(words):
                    continue
            name, at = tool_of(words, i)
            what = kind(name, words[at + 1:])
            for start, end, number in job_values(name, words[at + 1:]) if what else []:
                set_jobs(offset + start, offset + end, number)
            prefix = ""
            if (locked or (what == "heavy" or timed(found, offset, words, front, i)) and queue) and not inside:
                prefix = call + " heavy -- "
                if narrow and mine:
                    prefix += "env %s " % " ".join("%s=%s" % x for x in sorted(mine.items()))
            waits = waits or inside or bool(prefix)
            if prefix:
                edits.append((offset + words[front].start, offset + words[front].start, prefix))
    except (Unclear, RecursionError):
        return command, False
    for start, end, new in sorted(edits, reverse=True):
        command = command[:start] + new + command[end:]
    return command, waits


def switch():
    """-> (how to call agents-load, the jobs it allows now, whether these are fewer than the processors), or None where it is not installed or does not answer."""
    if os.environ.get("V1RUS_HEAVY", "1").strip().lower() in ("0", "off", "false", "no"):
        return None
    home = os.path.expanduser("~/.local/bin/agents-load")      # a service may have a short PATH
    call = "agents-load" if shutil.which("agents-load") else home if os.access(home, os.X_OK) else None
    if not call:
        return None
    try:
        jobs = int(subprocess.run([call, "jobs"], capture_output=True, text=True, timeout=5).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return (shlex.quote(call), jobs, jobs < (os.cpu_count() or 1)) if jobs > 0 else None


def limited(command):
    """For the harness's own checks: the command with the number of jobs of the mode, without waiting for the lock. Never raises."""
    try:
        now = switch()
        return rewrite(command, now[1], now[2], lock=False, call=now[0])[0] if now else command
    except Exception:                             # a limit must never stop a check
        return command


NOTICE = (
    "This computer has the developer's switch for agents' heavy work, `agents-load` (Normal: one heavy job at a time, few processors; Max: all "
    "processors). Builds, test runs and linters in your shell commands are put under it by a hook, with the right number of jobs: write them "
    "plainly, without `-j N`, job variables or `flock`. In a script you write, start each heavy command as `agents-load heavy -- CMD`, also "
    "without `-j`, and never inside a `flock` of the same lock. In Normal a heavy command may first wait in a queue without output: run a long "
    "one in the background.")


def main():
    try:
        event = json.load(sys.stdin)
        now = switch()
        if not now:
            return 0
        name = event.get("hook_event_name")
        if name == "SessionStart":
            print(json.dumps({"hookSpecificOutput": {"hookEventName": name, "additionalContext": NOTICE}}))
        elif name == "PreToolUse":
            data = event.get("tool_input") or {}
            old = data.get("command") or ""
            new, waits = rewrite(old, now[1], now[2], call=now[0], env=os.environ)
            changed = dict(data, command=new)
            if waits and now[2] and event.get("tool_name") == "Bash" and not data.get("run_in_background"):
                changed["timeout"] = max(int(data.get("timeout") or 0), LONGEST_MS)
            if changed != data:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": name, "updatedInput": changed}}))
    except Exception:
        pass                                      # a limit must never break a session
    return 0


if __name__ == "__main__":
    sys.exit(main())
