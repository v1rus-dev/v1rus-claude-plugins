#!/usr/bin/env python3
"""PreToolUse hook: deliver path-scoped rules that a plugin otherwise cannot ship.

Claude Code supports `.claude/rules/*.md` with a `paths:` frontmatter glob list, loaded
lazily when a matching file enters context. Plugins have no equivalent component, so this
hook reproduces the behaviour: before an edit, every rule in this plugin's `rules/`
directory whose `paths:` globs match the target file is injected as `additionalContext`.

A shell command that writes files (`cat > f <<EOF`, `sed -i`, a `python3 -` heredoc, `cp`,
`mv`, ...) counts as an edit too, or a session writing code that way would never see the
rules. Which files it writes cannot be parsed reliably (variables, `cd`, paths built in a
script), so every path-like word in a writing command is a candidate, with simple `NAME=value`
assignments expanded. A false match only injects a rule early, once per session.

A rule body is injected at most once per session — after that it is already in context and
re-sending it is waste. `PreCompact` clears the marker, so the rules come back after a
compaction drops them.

Each v1rus plugin layer ships its own copy of this script and its own `rules/` directory
on purpose: `${CLAUDE_PLUGIN_ROOT}` resolves per plugin, so a layer cannot read a sibling's
rules, and keeping the copies independent means each layer installs and works alone.

Project overrides: a project's own `.claude/rules/<name>.md` replaces this plugin's
`rules/<name>.md` of the same name, globs included; a differently named project rule adds to
the plugin's. The project is CLAUDE_PROJECT_DIR (or cwd) and its ancestors up to its git root,
the directories Claude Code reads `.claude/rules/` from; files outside it keep the plugin rule.
Claude Code loads a matching project rule itself when Read or Write touch a file, but not for a
shell write, and Codex / OpenCode (V1RUS_HOST set by their adapters) never do: in those cases
this hook injects the project copy, if its own `paths:` match, in place of the plugin's.

A rule can also be scoped to a package (a crate, a module, a workspace member) by the nearest
manifest above the edited file, inside the project: `manifest: Cargo.toml` names the file, and
`manifest-any:` (one regex must match its text), `manifest-none:` (no regex may match) and
`manifest-files:` (one path relative to the manifest's directory must exist) narrow it. Without a
manifest the rule does not apply; without `manifest:` the keys are ignored. Regexes are Python `re`
in multiline mode; an invalid one makes the rule not apply.

At SessionStart the hook reports, one line each, which of this plugin's rules and skills the
project replaces, so a stale project copy does not go unnoticed. It compares names only and is
silent when nothing collides. Every failure is silent: a hook must never break a session.
"""

import hashlib
import json
import os
import re
import sys

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES_DIR = os.path.join(PLUGIN_ROOT, "rules")


def plugin_name() -> str:
    """The plugin's name from its manifest. An install from the cache lives in
    `<plugin>/<version>/`, so the directory name is the version, not the name."""
    try:
        with open(os.path.join(PLUGIN_ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as handle:
            name = json.load(handle).get("name")
        if isinstance(name, str) and name:
            return name
    except (OSError, ValueError, AttributeError):
        pass
    return os.path.basename(PLUGIN_ROOT)


PLUGIN_NAME = plugin_name()

FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)


def state_dir() -> str:
    """Where the per-session 'already injected' markers live.

    CLAUDE_PLUGIN_DATA survives plugin updates and is the documented place for this;
    fall back to a temp dir so the hook still works if it is unset.
    """
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(
        os.environ.get("TMPDIR", "/tmp"), f"{PLUGIN_NAME}-rules"
    )
    return os.path.join(base, "injected")


def git_root(start: str) -> str:
    """Nearest ancestor of `start` holding `.git` (a directory, or a file in a worktree); '' if none."""
    current = os.path.abspath(start)
    while True:
        if os.path.exists(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return ""
        current = parent


def project_roots(cwd: str) -> list[str]:
    """CLAUDE_PROJECT_DIR (or cwd) and its ancestors up to its git root, innermost first."""
    start = os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or cwd or os.getcwd())
    top = git_root(start) or start
    roots, current = [start], start
    while current != top:
        parent = os.path.dirname(current)
        if parent == current:
            break
        roots.append(parent)
        current = parent
    return roots


def project_rule(name: str, path: str, cwd: str) -> str:
    """The project's `.claude/rules/<name>` that replaces the plugin rule for `path`, or ''.

    Only for a file inside the project: elsewhere the project's rules do not reach the model."""
    roots = project_roots(cwd)
    absolute = os.path.abspath(os.path.join(cwd or os.getcwd(), path))
    top = roots[-1]
    if os.path.commonpath([absolute, top]) != top:
        return ""
    for root in roots:
        candidate = os.path.join(root, ".claude", "rules", name)
        if os.path.isfile(candidate):
            return candidate
    return ""


def collisions(cwd: str) -> list[str]:
    """One line per project rule or skill that replaces one of this plugin's."""
    lines = []
    for root in project_roots(cwd):
        rules_dir = os.path.join(root, ".claude", "rules")
        if os.path.isdir(rules_dir) and os.path.isdir(RULES_DIR):
            for name in sorted(os.listdir(RULES_DIR)):
                if name.endswith(".md") and name != "README.md" and os.path.isfile(os.path.join(rules_dir, name)):
                    lines.append(
                        f"v1rus: project rule .claude/rules/{name} replaces {PLUGIN_NAME} rules/{name}: "
                        "the plugin copy is not injected and the project copy is authoritative; "
                        "if it looks outdated, tell the developer."
                    )
        skills_dir = os.path.join(root, ".claude", "skills")
        plugin_skills = os.path.join(PLUGIN_ROOT, "skills")
        if os.path.isdir(skills_dir) and os.path.isdir(plugin_skills):
            for name in sorted(os.listdir(plugin_skills)):
                if os.path.isfile(os.path.join(skills_dir, name, "SKILL.md")):
                    lines.append(
                        f"v1rus: project skill {name} replaces {PLUGIN_NAME}:{name}: use the project copy for "
                        "its content (v1rus gates and hard rules still apply); if it looks outdated, tell the developer."
                    )
    return list(dict.fromkeys(lines))


def unquote(value: str) -> str:
    """Drop one matching pair of surrounding quotes; a quote inside the value (a regex) stays."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value.strip("\"'")


def parse_list(text: str, key: str) -> list[str]:
    """Extract the list under `key:` (block or inline `[a, b]`) from a rule's YAML frontmatter.

    Deliberately a small hand-rolled reader instead of PyYAML: hooks must run on a bare
    python3 with no site-packages.
    """
    match = FRONTMATTER.match(text)
    if not match:
        return []
    items: list[str] = []
    in_list = False
    head = re.compile(r"^" + re.escape(key) + r":\s*$")
    inline_re = re.compile(r"^" + re.escape(key) + r":\s*\[(.*)\]\s*$")
    for raw in match.group(1).splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if head.match(line):
            in_list = True
            continue
        if in_list:
            item = re.match(r"^\s*-\s*(.+?)\s*$", line)
            if item:
                items.append(unquote(item.group(1)))
                continue
            in_list = False
        inline = inline_re.match(line)
        if inline:
            items.extend(unquote(p) for p in inline.group(1).split(",") if p.strip())
    return [i for i in items if i]


def parse_paths(text: str) -> list[str]:
    return parse_list(text, "paths")


def parse_scalar(text: str, key: str) -> str:
    match = FRONTMATTER.match(text)
    if not match:
        return ""
    for line in match.group(1).splitlines():
        found = re.match(r"^" + re.escape(key) + r":\s*(\S.*?)\s*$", line)
        if found:
            return unquote(found.group(1))
    return ""


def manifest_scope(text: str) -> dict:
    """The rule's package scope from its frontmatter; {} when the rule has none."""
    name = parse_scalar(text, "manifest")
    if not name:
        return {}
    return {"name": name, "any": parse_list(text, "manifest-any"),
            "none": parse_list(text, "manifest-none"), "files": parse_list(text, "manifest-files")}


def nearest_manifest(path: str, name: str, cwd: str) -> str:
    """The nearest `name` file at or above `path`'s directory, not above the project's top; '' if none."""
    absolute = os.path.abspath(os.path.join(cwd or os.getcwd(), path))
    top = project_roots(cwd)[-1]
    if os.path.commonpath([absolute, top]) != top:
        top = os.path.dirname(absolute)
    current = absolute if os.path.isdir(absolute) else os.path.dirname(absolute)
    while True:
        candidate = os.path.join(current, name)
        if os.path.isfile(candidate):
            return candidate
        if current == top:
            return ""
        parent = os.path.dirname(current)
        if parent == current:
            return ""
        current = parent


def in_scope(path: str, scope: dict, cwd: str) -> bool:
    """Whether the package that owns `path` satisfies the rule's manifest scope."""
    if not scope:
        return True
    try:
        manifest = nearest_manifest(path, scope["name"], cwd)
        if not manifest:
            return False
        with open(manifest, encoding="utf-8") as handle:
            body = handle.read()
        if scope["any"] and not any(re.search(rx, body, re.M) for rx in scope["any"]):
            return False
        if any(re.search(rx, body, re.M) for rx in scope["none"]):
            return False
    except (OSError, ValueError, re.error):
        return False
    base = os.path.dirname(manifest)
    return not scope["files"] or any(os.path.exists(os.path.join(base, f)) for f in scope["files"])


_GLOB_CACHE: dict[str, "re.Pattern[str]"] = {}


def glob_regex(glob: str) -> "re.Pattern[str]":
    """Claude Code `.claude/rules` glob semantics: `**/` is zero or more directories, a trailing `/**`
    is anything below, `*` and `?` stay inside one path segment. No `{a,b}` braces."""
    cached = _GLOB_CACHE.get(glob)
    if cached:
        return cached
    out, i = [], 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif glob.startswith("**", i):
            out.append(".*")
            i += 2
        elif glob[i] == "*":
            out.append("[^/]*")
            i += 1
        elif glob[i] == "?":
            out.append("[^/]")
            i += 1
        elif glob[i] == "[":
            end = glob.find("]", i + 1)
            if end == -1:
                out.append(re.escape(glob[i]))
                i += 1
            else:
                body = glob[i + 1:end]
                if body.startswith("!"):
                    body = "^" + body[1:]
                out.append("[" + body.replace("\\", "\\\\") + "]")
                i = end + 1
        else:
            out.append(re.escape(glob[i]))
            i += 1
    pattern = re.compile("".join(out) + r"\Z")
    _GLOB_CACHE[glob] = pattern
    return pattern


def matches(path: str, globs: list[str], cwd: str = "") -> bool:
    """`path` against `globs`, which are relative to the project root (CLAUDE_PROJECT_DIR or cwd).
    A path outside the project is matched as given, so only `**/` globs can reach it."""
    candidates = set()
    if os.path.isabs(path) or cwd:
        root = os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or cwd or os.getcwd())
        absolute = os.path.abspath(os.path.join(cwd or os.getcwd(), path))
        try:
            relative = os.path.relpath(absolute, root).replace(os.sep, "/")
        except ValueError:  # another drive on Windows
            relative = ".."
        if relative != ".." and not relative.startswith("../"):
            candidates.add(relative)
    if not candidates:
        # Outside the project, or a relative path without a cwd: directories above the project root
        # must not count, so the path as given is used only here.
        candidates.add(path.replace(os.sep, "/").lstrip("/"))
    for glob in globs:
        regex = glob_regex(glob)
        if any(regex.match(candidate) for candidate in candidates):
            return True
    return False


# A command that may write files: redirection into a file, in-place editors, copies, scripts.
SHELL_WRITE = re.compile(
    r"(?<![0-9&>=-])>>?(?!>)(?!\s*(?:&|/dev/null|/tmp/|\d))"
    r"|\bsed\s+(?:-\w+\s+)*-[a-zA-Z]*i"
    r"|\bperl\s+-\w*i"
    r"|\btee\b"
    r"|\b(?:cp|mv|install|touch|patch|ln)\s"
    r"|\bgit\s+(?:apply|checkout|restore|mv)\b"
    r"|\b(?:python3?|node|ruby|perl|bash|sh)\b[^|;&\n]{0,400}(?:<<|\s-c\s|\s-e\s|\s-\s|\s-$)"
)
ASSIGN = re.compile(r"(?:^|[\s;&(])([A-Za-z_][A-Za-z0-9_]*)=(['\"]?)([^\s'\";&|]+)\2")
PATH_WORD = re.compile(r"[\w.@+~${}/-]+")
# A text written with cat or tee: its target counts, what the text mentions does not.
NOTE = re.compile(r"^([^\n]*\b(?:cat|tee)\b[^\n|]*<<-?[ \t]*(['\"]?)(\w+)\2[^\n]*)\n.*?^\t*\3[ \t]*$", re.M | re.S)


def shell_paths(command: str) -> list[str]:
    """Path-like words of a command that may write files; [] for one that only reads."""
    if "<<" in command:
        command = NOTE.sub(r"\1", command)
    if not SHELL_WRITE.search(command):
        return []
    names = {}
    for name, _, value in ASSIGN.findall(command):
        names.setdefault(name, value)

    def expand(word: str) -> str:
        for _ in range(3):
            new = re.sub(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?", lambda m: names.get(m.group(1), m.group(0)), word)
            if new == word:
                break
            word = new
        return word

    paths = []
    for word in PATH_WORD.findall(command):
        word = expand(word.rstrip("-.@+~${/"))
        if "." in word or "/" in word or word[:1].isupper():
            while word.startswith("./"):
                word = word[2:]                 # "./.github/x" -> ".github/x": keep a dot-directory's dot
            paths.append(word)
    return paths


def target_paths(tool_name: str, tool_input: dict) -> list[str]:
    if tool_name == "Bash":
        return shell_paths(str(tool_input.get("command") or ""))
    paths = []
    single = tool_input.get("file_path") or tool_input.get("filePath")
    if single:
        paths.append(single)
    for edit in tool_input.get("edits", []) or []:
        nested = edit.get("file_path") or edit.get("filePath")
        if nested:
            paths.append(nested)
    return paths


def rule_chunk(marker_dir: str, key: str, text: str, label: str) -> str:
    """The rule body with its header, once per session (marker keyed by `key`); '' otherwise."""
    marker = os.path.join(marker_dir, hashlib.sha1(key.encode()).hexdigest())
    if os.path.exists(marker):
        return ""
    body = FRONTMATTER.sub("", text, count=1).strip()
    if not body:
        return ""
    try:
        open(marker, "a").close()
    except OSError:
        pass
    return f"<!-- {label} — applies to the file being edited -->\n{body}"


def project_rule_applies(rule_file: str, path: str, cwd: str) -> bool:
    """Whether a project rule's own `paths:` match `path`, relative to the project root that holds
    it. A project rule without `paths:` is always loaded by Claude Code, so only another host needs it."""
    try:
        with open(rule_file, encoding="utf-8") as handle:
            globs = parse_paths(handle.read())
    except (OSError, ValueError):
        return False
    if not globs:
        return bool(os.environ.get("V1RUS_HOST"))
    root = os.path.dirname(os.path.dirname(os.path.dirname(rule_file)))
    absolute = os.path.abspath(os.path.join(cwd or os.getcwd(), path))
    return matches(os.path.relpath(absolute, root), globs)


def project_chunk(marker_dir: str, rule_file: str) -> str:
    """The project's replacing rule, once per session."""
    try:
        with open(rule_file, encoding="utf-8") as handle:
            text = handle.read()
    except (OSError, ValueError):
        return ""
    return rule_chunk(marker_dir, "project:" + rule_file, text, f"project .claude/rules/{os.path.basename(rule_file)}")


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)

    if data.get("hook_event_name") == "PreCompact":
        # Forget what was injected so the rules return after context is compacted.
        marker_dir = os.path.join(state_dir(), str(data.get("session_id", "unknown")))
        if os.path.isdir(marker_dir):
            for name in os.listdir(marker_dir):
                try:
                    os.remove(os.path.join(marker_dir, name))
                except OSError:
                    pass
        sys.exit(0)

    if data.get("hook_event_name") == "SessionStart":
        try:
            lines = collisions(str(data.get("cwd") or ""))
        except OSError:
            lines = []
        if lines:
            print(json.dumps({
                "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "\n".join(lines)}
            }))
        sys.exit(0)

    if not os.path.isdir(RULES_DIR):
        sys.exit(0)

    cwd = str(data.get("cwd") or "")
    tool_name = data.get("tool_name", "")
    # Claude Code loads a project rule itself on Read/Write/Edit, not on a shell write; other
    # hosts never load `.claude/rules/`. Then the project copy is ours to deliver.
    deliver_project = tool_name == "Bash" or bool(os.environ.get("V1RUS_HOST"))
    paths = target_paths(tool_name, data.get("tool_input", {}) or {})
    if not paths:
        sys.exit(0)

    marker_dir = os.path.join(state_dir(), str(data.get("session_id", "unknown")))
    os.makedirs(marker_dir, exist_ok=True)

    chunks = []
    for name in sorted(os.listdir(RULES_DIR)):
        if not name.endswith(".md"):
            continue
        rule_path = os.path.join(RULES_DIR, name)
        try:
            with open(rule_path, encoding="utf-8") as handle:
                text = handle.read()
        except OSError:
            continue

        globs = parse_paths(text)
        if not globs:
            continue
        scope = manifest_scope(text)
        # A path inside a project that replaces the rule follows the project copy and its own
        # `paths:` (which may be wider than the plugin's); any other path follows the plugin rule.
        own, replaced = False, ""
        for p in paths:
            project = project_rule(name, p, cwd)
            if not project:
                own = own or (matches(p, globs, cwd) and in_scope(p, scope, cwd))
            elif deliver_project and not replaced and project_rule_applies(project, p, cwd):
                replaced = project
        for chunk in (rule_chunk(marker_dir, name, text, f"{PLUGIN_NAME}/rules/{name}") if own else "",
                      project_chunk(marker_dir, replaced) if replaced else ""):
            if chunk:
                chunks.append(chunk)

    if not chunks:
        sys.exit(0)

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "additionalContext": "\n\n".join(chunks),
        }
    }))
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:  # fail open: a broken rule engine must never block an edit or a session
        sys.exit(0)
