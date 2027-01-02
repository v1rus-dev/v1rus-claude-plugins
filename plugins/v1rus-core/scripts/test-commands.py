"""Does a shell command run tests, and is it a run of the whole suite? For the mission runner, v1rus-accept and the
mission hooks. Knows the common runners of every stack by name; a project's own wrapper only by a name that says so
(`scripts/test.sh`, `npm run test:unit`, `make test`). Standard library only, never runs anything."""

import re
import shlex

NAME = re.compile(r"(?:^|[-_.:])(?:tests?|e2e|specs?|coverage)(?:$|[-_.:])", re.I)
NOT_RUN = re.compile(r"build|compile|lint|fmt|format|type-?check|tsc|install|clean|generate", re.I)     # `build-tests`, `lint:test`
RUNNERS = {"pytest", "py.test", "nosetests", "vitest", "jest", "mocha", "ava", "karma", "jasmine", "ctest", "rspec", "phpunit", "pest",
           "bats", "gotestsum", "ginkgo", "cargo-nextest", "wtr", "web-test-runner"}
WRAPPERS = {"env", "time", "nice", "ionice", "nohup", "exec", "command", "xvfb-run", "npx", "bunx", "pnpx", "cross-env", "dotenv", "caffeinate",
            "stdbuf", "sudo", "!", "{", "then", "do", "if", "else", "elif", "while", "until"}
# What guards and prepares the real commands of a line. Only as a plain word: `./test` is a script of the project.
PLUMBING = {"test", "[", "[[", "/bin/test", "/usr/bin/test", "/bin/[", "/usr/bin/[", "cd", "pushd", "popd", "export", "unset", "set", "shopt", "local",
            "declare", "readonly", "source", ".", "trap", "ulimit", "umask", "true", "false", ":", "echo", "printf", "sleep", "wait", "exit", "return",
            "command", "type", "which", "hash", "fi", "done", "esac", "}"}
VIA = {("uv", "run"), ("poetry", "run"), ("pipenv", "run"), ("hatch", "run"), ("rye", "run"), ("bundle", "exec"), ("pnpm", "exec"),
       ("pnpm", "dlx"), ("yarn", "dlx"), ("yarn", "exec"), ("npm", "exec"), ("bun", "x"), ("mise", "exec"), ("direnv", "exec"), ("agents-load", "heavy")}
SCRIPTED = {"npm", "pnpm", "yarn", "bun", "turbo", "nx", "lerna", "moon", "make", "gmake", "just", "task", "ninja", "rake", "melos",
            "composer", "xtask", "deno", "invoke", "inv", "mage", "meson", "bazel", "bazelisk", "buck2", "cabal", "stack", "lein", "zig",
            "mix", "swift", "dart", "flutter", "rails", "artisan", "manage.py"}
SHELLS = {"sh", "bash", "zsh", "dash"}
ONE_ONLY = re.compile(r"--?(?:lf|last-failed|failed\w*|rerun[\w-]*|only[\w-]*(?::.*)?|changed[\w-]*|related[\w-]*|affected|lib|bins?|doc)$", re.I)
GRADLE_RUN = re.compile(r"(?:test|check|build|buildNeeded|buildDependents|allTests|deviceCheck|connected\w*|test(?!Classes|Fixtures)[A-Z]\w*|\w+Tests?)$")
GRADLE_NOT = re.compile(r"(?:compile|assemble|package|process|bundle|link|lint|detekt|ktlint|generate|ksp|kapt|install|merge|clean)|\w*Classes$")
RAN = re.compile(
    r"^test result: \w+\. [1-9]\d* passed|\b[1-9]\d* tests? run: |^Tests run: [1-9]|^\s*Tests:?\s+(?:\d+ \w+[,|]?\s+)*[1-9]\d* passed|"
    r"^=+ .*\b[1-9]\d* passed\b.* =+$|^Ran [1-9]\d* tests? in |^--- PASS: |^ok\s+\S+\s+(?:[\d.]+s|\(cached\))|\bExecuted [1-9]\d* tests?,|"
    r"^\s*(?:Passed|Failed)!\s+- Failed:", re.M)


def segments(command):
    """The simple commands of a shell line, as word lists without redirections and the text of here-documents."""
    command = re.sub(r"(<<-?\s*(['\"]?)(\w+)\2[^\n]*)\n(?:.*\n)*?\s*\3(?=\s|$)", r"\1", str(command))
    text = re.sub(r"\d?>&\d|&>>?", " > /dev/null ", command.replace("\\\n", " ")).replace("\n", " ; ")
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()")
        lex.whitespace_split, lex.commenters = True, ""
        words = list(lex)
    except ValueError:                            # an open quote: still better than nothing
        words = re.sub(r"([;&|()]+)", r" \1 ", text).split()
    out, skip = [[]], False
    for w in words:
        if skip:
            skip = False
        elif re.fullmatch(r"[;&|()]+", w):
            out.append([])
        elif re.match(r"\d?[<>]", w):
            skip = bool(re.fullmatch(r"\d?[<>]+", w))
        else:
            out[-1].append(w)
    return [s for s in out if s]


def base(word):
    return re.sub(r"\.(?:exe|cmd|bat)$", "", word.replace("\\", "/").rsplit("/", 1)[-1])


def bare(words):
    """Without variables and wrappers in front: `CI=1 timeout 60 npx vitest` -> `vitest`."""
    words = list(words)
    while words:
        w = base(words[0])
        if w == "command" and re.match(r"-\w*[vV]", "".join(words[1:2])):
            break                                 # `command -v pytest` only asks whether it is there
        if re.match(r"[A-Za-z_]\w*=", words[0]) or w in WRAPPERS:
            words.pop(0)
            while words and w in WRAPPERS and words[0].startswith("-"):
                option = words.pop(0)
                if w in ("nice", "ionice") and option in ("-n", "-c") and words:
                    words.pop(0)
        elif w in ("timeout", "gtimeout"):
            words.pop(0)
            while words and (words[0].startswith("-") or re.fullmatch(r"[\d.]+[smhd]?", words[0])):
                words.pop(0)
        elif tuple([w] + words[1:2]) in VIA:
            words = words[2:]
            while words and words[0].startswith("-"):
                words.pop(0)
        else:
            break
    return words


def plumbing(words):
    """Shell plumbing, no work of its own: a guard, a change of folder or variable, a syntax check (`bash -n x.sh`)."""
    words = bare(words)
    if not words or words[0] in PLUMBING:
        return True
    tool, options = base(words[0]), []
    for w in words[1:]:
        if not w.startswith("-"):
            break
        options.append(w)
    if tool in SHELLS:
        return any(re.fullmatch(r"-[a-z]*n[a-z]*", w) for w in options)
    return bool({"node": {"-c", "--check"}, "ruby": {"-c"}, "perl": {"-c"}, "php": {"-l"}}.get(tool, set()) & set(options))


def work(command):
    """The simple commands of a shell line that do something, without the plumbing between them."""
    return [bare(s) for s in segments(command) if not plumbing(s)]


def named(word):
    """A script or task name that says it runs tests."""
    name = base(word)
    return bool(NAME.search(re.sub(r"\.\w{1,4}$", "", name))) and not NOT_RUN.search(name)


def one_runs(words):
    words = bare(words)
    if plumbing(words):
        return False
    tool, rest = base(words[0]), words[1:]
    plain = [w for w in rest if not w.startswith(("-", "+"))]
    first = plain[0] if plain else ""
    if tool in SHELLS or tool == "eval":
        if "-c" in rest or any(re.fullmatch(r"-\w*c", w) for w in rest) or tool == "eval":
            return any(runs_tests(w) for w in plain)
        return bool(first) and named(first)
    if re.fullmatch(r"python[\d.]*|py|pypy\d*|node|tsx|ts-node|ruby|perl|php", tool):
        if "-m" in rest and rest.index("-m") + 1 < len(rest):
            return one_runs([rest[rest.index("-m") + 1]] + rest[rest.index("-m") + 2:])
        if tool == "node" and "--test" in rest:
            return True
        return bool(first) and (one_runs(plain) if base(first) in SCRIPTED or base(first) in RUNNERS else named(first))
    if {"--version", "--help"} & set(rest[:rest.index("--")] if "--" in rest else rest):
        return False                              # `cargo nextest --version && ...`: is it installed?
    if tool == "unittest":
        return True
    if tool in RUNNERS:
        return not any(w in ("--collect-only", "--co", "--version", "--help", "--listTests", "--clearCache", "-N", "--show-only", "init", "install", "list")
                       for w in rest)
    if tool in ("tox", "nox"):
        return not any(re.search(r"lint|type|mypy|fmt|format|build|docs", w) for w in plain) and not set(rest) & {"-l", "--list"}
    if tool in ("playwright", "cypress", "maestro"):
        return first in ("test", "run", "component")
    if tool == "cargo":
        if first == "nextest":
            return "--no-run" not in rest and plain[1:2] not in (["list"], ["archive"], ["show-config"])
        if first in ("test", "t", "bench", "tarpaulin", "llvm-cov", "mutants", "careful"):
            return "--no-run" not in rest
        return first in ("make", "xtask", "just") and any(named(w) for w in plain[1:])
    if tool == "go":
        run = next((rest[i + 1] if w in ("-run", "--run") and i + 1 < len(rest) else w.partition("=")[2]
                    for i, w in enumerate(rest) if re.match(r"--?run(?:=|$)", w)), None)
        return first == "test" and "-c" not in rest and run not in ("^$", "XXX", "NONE")
    if tool in ("gradle", "gradlew"):
        out = [rest[i + 1] for i, w in enumerate(rest) if w in ("-x", "--exclude-task") and i + 1 < len(rest)]
        valued = {i + 1 for i, w in enumerate(rest) if w in ("-x", "--exclude-task", "-p", "--project-dir", "-b", "-c", "-I", "--tests")}
        tasks = [w.rsplit(":", 1)[-1] for i, w in enumerate(rest) if i not in valued and not w.startswith("-")]
        hits = [t for t in tasks if GRADLE_RUN.match(t) and not GRADLE_NOT.match(t)]
        if any(re.search("test", w, re.I) for w in out):          # `build -x test` compiles and lints
            hits = [t for t in hits if t not in ("build", "check", "buildNeeded", "buildDependents")]
        return bool(hits)
    if tool in ("mvn", "mvnw", "mvnd"):
        skipped = any(re.match(r"-D(?:skipTests|maven\.test\.skip)(?:=true)?$", w) for w in rest)
        return not skipped and any(w in ("test", "package", "verify", "install", "deploy", "integration-test")
                                   or w.startswith(("surefire:", "failsafe:")) for w in plain)
    if tool == "dotnet":
        return first in ("test", "vstest") or plain[:2] == ["watch", "test"]
    if tool == "xcodebuild":
        return "test" in plain or "test-without-building" in plain
    if tool == "sbt":
        return any(re.search(r"(?:^|[/:\s])(?:test|testOnly|testQuick)\b", w) for w in plain)
    if tool == "cmake":
        return any(w in ("test", "check") for w in plain)
    if tool == "adb":
        return "instrument" in plain
    if tool in SCRIPTED:
        if tool in ("make", "gmake", "ninja") and "check" in plain:
            return True
        if tool in ("npm", "bun", "pnpm", "yarn") and first in ("install", "i", "add", "ci", "remove"):
            return False
        if tool in ("npm", "bun") and first == "t":
            return True
        if tool in ("nx", "turbo", "bazel", "bazelisk", "buck2", "flutter", "dart", "swift", "deno") and not (first in ("run", "affected", "run-many") or named(first)):
            return False                          # the other words are what it works on: `nx build test-utils`, `flutter analyze test`
        valued = {i + 1 for i, w in enumerate(rest) if w in ("--filter", "-F", "-w", "--workspace", "--cwd", "-C", "--prefix", "--dir", "-p")}
        return any(named(w) or base(w) in RUNNERS for i, w in enumerate(rest) if i not in valued and not w.startswith("-"))
    return named(words[0])


def runs_tests(command):
    return any(one_runs(s) for s in segments(command))


def clean(command):
    return " ".join(str(command).split())


def covers(words, part):
    """The simple command `words` runs all that `part` runs: the same words, and no option that narrows it."""
    words, part = bare(words), bare(part)
    if not words or not part or base(words[0]) != base(part[0]):
        return False
    plain = lambda ws: sorted(w for w in ws[1:] if not w.startswith("-") and w != ".")
    extra = [w for w in words[1:] if w.startswith("-") and w not in part]
    return plain(words) == plain(part) and not any(ONE_ONLY.match(w) or "=" in w and not w.startswith("-P") for w in extra)


def runs_whole(command, suite):
    """`command` runs the whole of `suite` again, perhaps with other options or piped somewhere."""
    if not isinstance(suite, str) or not suite.strip():
        return False
    if clean(command) == clean(suite):
        return True
    mine, its = work(command), work(suite)
    if any(runs_whole(w, suite) for s in mine if base(s[0]) in SHELLS and "c" in "".join(x for x in s[1:2] if x[0] == "-")
           for w in s[2:]):
        return True
    tests = [s for s in its if one_runs(s)]
    folder = lambda line: [s for s in segments(line) if s[0] == "cd"]
    fixed = any(s[1:] and s[1].startswith("/") for s in folder(suite))
    if any(s not in folder(suite) and s[1:] not in ([], ["."]) and (fixed or not s[1].startswith("/")) for s in folder(command)):
        return False                              # in a sub-folder it is a part of the project
    if tests:                                     # its slowest command alone is a run of the suite; a build before it is not
        return any(covers(s, t) for s in mine for t in tests)
    return bool(its) and all(any(covers(s, t) for s in mine) for t in its)


def contains(suite, slow):
    """`suite` has every test command of `slow` in it. An option in only one of them (`--ignored`, `-short`, `--runslow`) counts
    as another choice of tests: both commands were planned, so the difference is there on purpose. So does the folder or a variable."""
    def placed(line):
        out, setting = [], []
        for s in segments(line):
            if s[0] in ("cd", "pushd", "export", "source", ".") or all(re.match(r"[A-Za-z_]\w*=", w) for w in s):
                setting = setting + [s]
            elif not plumbing(s):
                words = bare(s)
                out.append((words, (base(words[0]), sorted(words[1:]), setting, [w for w in s[:len(s) - len(words)] if "=" in w])))
        return out
    mine, its = [key for _, key in placed(suite)], placed(slow)
    its = [key for words, key in its if one_runs(words)] or [key for _, key in its]
    return bool(its) and all(key in mine for key in its)


def says_tests_ran(output):
    """The output of a build shows that tests ran after all, behind a wrapper."""
    return bool(RAN.search(output or ""))
