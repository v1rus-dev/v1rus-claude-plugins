#!/usr/bin/env python3
"""Cargo feedback for a Rust session: profile report, check after an edit, gate before stopping.

One script, dispatched by `hook_event_name`:

- SessionStart: finds the project's Cargo packages, classifies each by its manifest (backend, cli,
  lib, android, embedded, desktop, wasm) and reports which v1rus Rust layer each profile needs, so
  the model can tell the developer which layer to install. It never installs anything.
- PostToolUse (Write/Edit/MultiEdit of a `.rs` file or `Cargo.toml`): runs
  `cargo check --message-format=short` for the package that owns the file and returns its errors
  as context. Silent when the check passes, when cargo is missing or when it times out; says so
  once when a package that failed is clean again. Marks the package as changed in this session.
- Stop: for every package changed in this session runs `cargo clippy -- -D warnings`, then
  `cargo nextest run` (fallback `cargo test`; no tests for embedded packages). A failure blocks the
  stop once with the trimmed output; the gate re-runs only after a further change to those packages
  (any tool: a file fingerprint is compared), at most MAX_BLOCKS times, and releases silently when the
  model stops again without changing them. A package only written by shell commands is not marked
  changed (PostToolUse sees Write/Edit only). No clippy component: the lint step is skipped.

Env: V1RUS_RUST_HOOKS=0 turns the check and the gate off; V1RUS_RUST_CHECK_TIMEOUT and
V1RUS_RUST_GATE_TIMEOUT (seconds) bound them. Every failure is silent: a hook must never break a
session. The profile markers are the single source for the `manifest-any` / `manifest-none`
regexes in the Rust layers' rules (tests/test_cargo_hooks.py keeps them in sync).
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

# Profile -> dependency names that mark it. Order matters for the report only.
PROFILES = {
    "embedded": ["esp-hal", "esp-backtrace", "esp-println", "esp-rtos", "esp-wifi", "esp-radio",
                 "embassy-executor", "embassy-time", "embassy-rp", "embassy-stm32", "embassy-nrf",
                 "cortex-m", "cortex-m-rt", "riscv-rt", "defmt", "panic-probe", "panic-halt",
                 "rp2040-hal", "embedded-hal", "embedded-hal-async"],
    "android": ["uniffi", "jni", "ndk", "ndk-context", "android_logger", "android-activity"],
    "backend": ["axum", "actix-web", "tonic", "poem", "rocket", "warp", "salvo", "sqlx", "sea-orm",
                "diesel", "async-graphql"],
    "cli": ["clap", "argh", "lexopt"],
    "desktop": ["tauri"],
    "wasm": ["wasm-bindgen"],
}

LAYERS = {
    "backend": "v1rus-rust-backend",
    "android": "v1rus-rust-android",
    "embedded": "v1rus-rust-embedded",
}

MAX_BLOCKS = 3
SKIP_DIRS = {"target", "node_modules", "build", "vendor", "dist", "out", "Pods"}


def dep_regexes(names):
    """The two manifest regexes that find a dependency on any of `names`: a key line
    (`axum = ...`, `axum.workspace = true`) and a dependency table (`[dependencies.axum]`)."""
    alt = "|".join(names)                    # crate names are [a-z0-9_-]: nothing to escape
    return [r"^\s*(%s)\s*[.=]" % alt, r"^\[.*dependencies\.(%s)\]" % alt]


PUBLISH_FALSE = r"^publish\s*=\s*false"
NATIVE_LIB = r'^crate-type\s*=\s*\[[^\]]*"(cdylib|staticlib)"'


def emit(obj):
    print(json.dumps(obj))
    sys.exit(0)


def read(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except (OSError, ValueError):
        return ""


def git_root(start):
    current = os.path.abspath(start)
    while True:
        if os.path.exists(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return ""
        current = parent


def project_dir(data):
    return os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd())


def profiles_of(manifest_text, manifest_dir):
    """Profiles of one package manifest; [] for a virtual workspace manifest."""
    if not re.search(r"^\[package\]", manifest_text, re.M):
        return []
    found = []
    for profile, names in PROFILES.items():
        if any(re.search(rx, manifest_text, re.M) for rx in dep_regexes(names)):
            found.append(profile)
    if re.search(NATIVE_LIB, manifest_text, re.M) and not ({"android", "wasm"} & set(found)):
        found.append("ffi")
    is_lib = os.path.isfile(os.path.join(manifest_dir, "src", "lib.rs"))   # same test as rules/rust-lib.md
    if is_lib and not re.search(PUBLISH_FALSE, manifest_text, re.M) and not re.search(NATIVE_LIB, manifest_text, re.M):
        found.append("lib")
    return found


def package_name(text):
    match = re.search(r"^\[package\][^\[]*?^name\s*=\s*\"([\w-]{1,64})\"", text, re.M | re.S)
    return match.group(1) if match else "?"


def find_manifests(root, limit=200, depth=5):
    out = []
    base_depth = root.rstrip(os.sep).count(os.sep)
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
        if current.count(os.sep) - base_depth >= depth:
            dirs[:] = []
        if "Cargo.toml" in files:
            out.append(os.path.join(current, "Cargo.toml"))
            if len(out) >= limit:
                break
    return out


def session_start(data):
    root = project_dir(data)
    manifests = find_manifests(root)
    if not manifests:
        sys.exit(0)
    lines, needed, unlayered = [], [], set()
    for manifest in manifests:
        text = read(manifest)
        profiles = profiles_of(text, os.path.dirname(manifest))
        if not re.search(r"^\[package\]", text, re.M):
            continue
        rel = os.path.relpath(os.path.dirname(manifest), root).replace(os.sep, "/")
        shown = ", ".join(profiles) or "plain"
        lines.append("- %s (%s): %s" % (rel, package_name(text), shown))
        for p in profiles:
            if p in LAYERS and LAYERS[p] not in needed:
                needed.append(LAYERS[p])
            if p in ("desktop", "wasm"):
                unlayered.add(p)
    if not lines:
        sys.exit(0)
    text = ["v1rus-rust: Cargo packages here and their profiles (rules apply per package, by its own Cargo.toml):"]
    text += lines[:40]
    if len(lines) > 40:
        text.append("- ... %d more" % (len(lines) - 40))
    if needed:
        text.append(
            "Layers these profiles need: %s. A layer is active when its skills (`<layer>:...`) are in "
            "your skill list; if one is missing, tell the developer once: "
            "`claude plugin install <layer>@v1rus-dev` (team-wide: add it to `.claude/settings.json` "
            "`enabledPlugins`). Never install or enable it yourself." % ", ".join(needed))
    if unlayered:
        text.append("%s: no v1rus layer; the core Rust rules apply." % ", ".join(sorted(unlayered)))
    emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "\n".join(text)}})


# ---------------------------------------------------------------- check and gate

def enabled():
    return os.environ.get("V1RUS_RUST_HOOKS", "1").strip().lower() not in ("0", "off", "false", "no")


def timeout_of(name, default):
    try:
        return max(5, int(os.environ.get(name, default)))
    except ValueError:
        return default


def state_path(session):
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(os.environ.get("TMPDIR", "/tmp"), "v1rus-rust-cargo")
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(session or "unknown"))
    return os.path.join(base, "cargo", safe + ".json")


def load_state(session):
    try:
        with open(state_path(session), encoding="utf-8") as handle:
            state = json.load(handle)
        if isinstance(state, dict):
            return state
    except (OSError, ValueError):
        pass
    return {}


def save_state(session, state):
    path = state_path(session)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(state, handle)
    except OSError:
        pass


def owning_manifest(path, data):
    """Nearest Cargo.toml with a [package] at or above `path`, not above the project's git root."""
    absolute = os.path.abspath(os.path.join(data.get("cwd") or os.getcwd(), path))
    start = project_dir(data)
    top = git_root(start) or start
    if os.path.commonpath([absolute, top]) != top:
        return ""
    current = os.path.dirname(absolute)
    while True:
        candidate = os.path.join(current, "Cargo.toml")
        if os.path.isfile(candidate) and re.search(r"^\[package\]", read(candidate), re.M):
            return candidate
        if current == top:
            return ""
        parent = os.path.dirname(current)
        if parent == current:
            return ""
        current = parent


def is_embedded(manifest):
    text = read(manifest)
    return any(re.search(rx, text, re.M) for rx in dep_regexes(PROFILES["embedded"]))


def run(cmd, cwd, timeout):
    """(returncode, combined output); returncode None on timeout or when the command cannot start.
    Runs in its own process group so a timeout also kills rustc and test binaries cargo started."""
    env = dict(os.environ, CARGO_TERM_COLOR="never", TERM="dumb")
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True, start_new_session=True)
    except OSError:
        return None, ""
    try:
        output, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            if hasattr(os, "killpg"):
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
        except OSError:
            pass
        proc.communicate()
        return None, ""
    return proc.returncode, output or ""


def fingerprint(manifests):
    """Newest mtime and count of the .rs / Cargo.toml files of the packages: changes on any write,
    whichever tool made it (Edit, a shell heredoc, cargo clippy --fix)."""
    newest, count = 0.0, 0
    for manifest in manifests:
        for current, dirs, files in os.walk(os.path.dirname(manifest)):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for name in files:
                if name.endswith(".rs") or name == "Cargo.toml":
                    try:
                        newest = max(newest, os.path.getmtime(os.path.join(current, name)))
                    except OSError:
                        continue
                    count += 1
    return "%d:%.6f" % (count, newest)


def has_clippy(cwd):
    code, _ = run(["cargo", "clippy", "--version"], cwd, 20)
    return code == 0


DIAG = re.compile(r"^\S.*?:\d+:\d+: (error|warning)")


def diagnostics(output, kinds=("error",), limit=30):
    picked = []
    for ln in output.splitlines():
        m = DIAG.match(ln)
        if m and m.group(1) in kinds:
            picked.append(ln)
    picked = list(dict.fromkeys(picked))
    if not picked:
        tail = [ln for ln in output.splitlines() if ln.strip() and not ln.lstrip().startswith(("Compiling", "Checking", "Blocking", "Downloaded", "Downloading", "Updating", "Locking", "Adding"))]
        picked = tail[-15:]
    extra = len(picked) - limit
    picked = picked[:limit]
    if extra > 0:
        picked.append("... %d more" % extra)
    return "\n".join(picked)[:5000]


def rel(path, data):
    try:
        return os.path.relpath(path, project_dir(data)).replace(os.sep, "/")
    except ValueError:
        return path


def post_tool(data):
    if not enabled() or not shutil.which("cargo"):
        sys.exit(0)
    tool_input = data.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("filePath") or ""
    if not (path.endswith(".rs") or os.path.basename(path) == "Cargo.toml"):
        sys.exit(0)
    manifest = owning_manifest(path, data)
    if not manifest:
        sys.exit(0)
    session = data.get("session_id")
    state = load_state(session)
    dirty = state.setdefault("dirty", [])
    if manifest not in dirty:
        dirty.append(manifest)
    state["edited"] = True
    cmd = ["cargo", "check", "--message-format=short", "--manifest-path", manifest]
    if not is_embedded(manifest):
        cmd.append("--all-targets")
    code, output = run(cmd, os.path.dirname(manifest), timeout_of("V1RUS_RUST_CHECK_TIMEOUT", 60))
    failing = state.setdefault("failing", [])
    message = ""
    if code is not None and code != 0:
        if manifest not in failing:
            failing.append(manifest)
        message = ("cargo check for %s after this edit fails (may be mid-change; fix before finishing):\n%s"
                   % (rel(manifest, data), diagnostics(output)))
    elif code == 0 and manifest in failing:
        failing.remove(manifest)
        message = "cargo check for %s is clean again." % rel(manifest, data)
    save_state(session, state)
    if message:
        emit({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message}})
    sys.exit(0)


def test_command(manifest):
    if shutil.which("cargo-nextest"):
        return ["cargo", "nextest", "run", "--manifest-path", manifest, "--no-fail-fast"], True
    return ["cargo", "test", "--manifest-path", manifest, "--no-fail-fast"], False


def stop(data):
    session = data.get("session_id")
    state = load_state(session)
    dirty = [m for m in state.get("dirty", []) if os.path.isfile(m)]
    if not dirty or not enabled() or not shutil.which("cargo"):
        sys.exit(0)
    blocks = int(state.get("blocks", 0))
    if blocks and not state.get("edited") and state.get("fingerprint") == fingerprint(dirty):
        save_state(session, {})                  # stopped again without editing: the failure is accepted
        sys.exit(0)
    if blocks >= MAX_BLOCKS:
        save_state(session, {})
        sys.exit(0)
    deadline = time.time() + timeout_of("V1RUS_RUST_GATE_TIMEOUT", 300)
    failures = []
    clippy_ok = has_clippy(os.path.dirname(dirty[0]))   # no clippy component: skip the lint, keep the tests
    for manifest in dirty:
        cwd, name = os.path.dirname(manifest), rel(manifest, data)
        embedded = is_embedded(manifest)
        clippy = ["cargo", "clippy", "--message-format=short", "--manifest-path", manifest]
        clippy += ([] if embedded else ["--all-targets"]) + ["--", "-D", "warnings"]
        code, output = run(clippy, cwd, max(5, int(deadline - time.time()))) if clippy_ok else (0, "")
        if code is None:
            save_state(session, {})
            sys.exit(0)                          # timed out: no verdict, no block
        if code != 0:
            failures.append("%s: cargo clippy -D warnings\n%s" % (name, diagnostics(output, ("error", "warning"))))
            continue
        if embedded:
            continue
        cmd, nextest = test_command(manifest)
        code, output = run(cmd, cwd, max(5, int(deadline - time.time())))
        if code is None:
            save_state(session, {})
            sys.exit(0)
        if code != 0 and not (nextest and code == 4):   # nextest 4 = no tests to run
            failing = [ln for ln in output.splitlines()
                       if re.search(r"(FAIL|panicked at|error(\[E\d+\])?:|failures:|test result: FAILED)", ln)]
            failures.append("%s: %s\n%s" % (name, " ".join(cmd[:3]), "\n".join(list(dict.fromkeys(failing))[:30])[:5000]
                                             or diagnostics(output)))
    if not failures:
        save_state(session, {})
        sys.exit(0)
    state.update({"dirty": dirty, "blocks": blocks + 1, "edited": False, "fingerprint": fingerprint(dirty)})
    save_state(session, state)
    emit({"decision": "block", "reason": (
        "v1rus-rust gate: clippy (-D warnings) and tests for the Cargo packages changed in this session "
        "are not green. Fix them and finish again. If the failure is intended (a red step, or the developer "
        "asked to stop here), say so and finish without editing: the gate then releases.\n\n"
        + "\n\n".join(failures))})


def main():
    try:
        data = json.load(sys.stdin)
    except (ValueError, OSError):
        sys.exit(0)
    if not isinstance(data, dict):
        sys.exit(0)
    event = data.get("hook_event_name")
    if event == "SessionStart":
        session_start(data)
    elif event == "PostToolUse":
        post_tool(data)
    elif event == "Stop":
        stop(data)
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:  # fail open
        sys.exit(0)
