"""Rust layers: per-crate rule scoping in path-rules.py, profile markers in sync, cargo-hooks.py."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGINS = ROOT / "plugins"
RUST_LAYERS = ["v1rus-rust", "v1rus-rust-backend", "v1rus-rust-android", "v1rus-rust-embedded"]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rules = load("path_rules_rust", PLUGINS / "v1rus-core" / "hooks" / "path-rules.py")
cargo_hooks = load("cargo_hooks", PLUGINS / "v1rus-rust" / "hooks" / "cargo-hooks.py")


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def package(name, deps="", extra=""):
    return '[package]\nname = "%s"\nversion = "0.1.0"\nedition = "2024"\n%s\n[dependencies]\n%s\n' % (name, extra, deps)


class MarkersInSyncTest(unittest.TestCase):
    """Rule frontmatter regexes are copies of PROFILES: they must not drift."""

    EXPECT = {
        ("v1rus-rust", "rust-std.md", "manifest-none"): "embedded",
        ("v1rus-rust", "rust-cli.md", "manifest-any"): "cli",
        ("v1rus-rust-backend", "rust-backend.md", "manifest-any"): "backend",
        ("v1rus-rust-android", "rust-ffi.md", "manifest-any"): "android",
        ("v1rus-rust-embedded", "rust-embedded.md", "manifest-any"): "embedded",
    }

    def test_rule_regexes_equal_profiles(self):
        for (plugin, rule, key), profile in self.EXPECT.items():
            text = (PLUGINS / plugin / "rules" / rule).read_text(encoding="utf-8")
            self.assertEqual(rules.parse_list(text, key), cargo_hooks.dep_regexes(cargo_hooks.PROFILES[profile]),
                             "%s/%s %s drifted from PROFILES[%r]" % (plugin, rule, key, profile))

    def test_lib_rule_uses_hook_constants(self):
        text = (PLUGINS / "v1rus-rust" / "rules" / "rust-lib.md").read_text(encoding="utf-8")
        self.assertEqual(rules.parse_list(text, "manifest-none"), [cargo_hooks.PUBLISH_FALSE, cargo_hooks.NATIVE_LIB])

    def test_every_scoped_rule_regex_compiles(self):
        import re
        for plugin in RUST_LAYERS:
            for rule in (PLUGINS / plugin / "rules").glob("*.md"):
                text = rule.read_text(encoding="utf-8")
                for key in ("manifest-any", "manifest-none"):
                    for rx in rules.parse_list(text, key):
                        re.compile(rx)

    def test_path_rules_copies_are_identical(self):
        ref = (PLUGINS / "v1rus-core" / "hooks" / "path-rules.py").read_bytes()
        for plugin in RUST_LAYERS:
            self.assertEqual((PLUGINS / plugin / "hooks" / "path-rules.py").read_bytes(), ref, plugin)


class Workspace(unittest.TestCase):
    """A mixed workspace: backend, cli, publishable lib, embedded firmware, android bridge."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp) / "proj"
        (self.root / ".git").mkdir(parents=True)
        write(self.root / "Cargo.toml", '[workspace]\nmembers = ["crates/*"]\nresolver = "3"\n')
        write(self.root / "crates/server/Cargo.toml", package("server", 'axum = { workspace = true }\ntokio = "1"\n'))
        write(self.root / "crates/server/src/main.rs", "fn main() {}\n")
        write(self.root / "crates/tool/Cargo.toml", package("tool", 'clap.workspace = true\n'))
        write(self.root / "crates/tool/src/main.rs", "fn main() {}\n")
        write(self.root / "crates/core/Cargo.toml", package("core-lib"))
        write(self.root / "crates/core/src/lib.rs", "\n")
        write(self.root / "crates/internal/Cargo.toml", package("internal", extra="publish = false"))
        write(self.root / "crates/internal/src/lib.rs", "\n")
        write(self.root / "crates/fw/Cargo.toml", package("fw", "[dependencies.esp-hal]\nversion = \"1\"\n"))
        write(self.root / "crates/fw/src/main.rs", "\n")
        write(self.root / "crates/fw/.cargo/config.toml", "[build]\n")
        write(self.root / "crates/bridge/Cargo.toml",
              package("bridge", 'uniffi = "0"\n', extra='[lib]\ncrate-type = ["cdylib", "lib"]'))
        write(self.root / "crates/bridge/src/lib.rs", "\n")
        write(self.root / "android/core/build.gradle.kts", 'dependencies { implementation("net.java.dev.jna:jna@aar") }\n')
        write(self.root / "android/core/src/main/kotlin/Repo.kt", "class Repo\n")
        write(self.root / "android/app/build.gradle.kts", "plugins {}\n")
        write(self.root / "android/app/src/main/kotlin/App.kt", "class App\n")
        write(self.root / "crates/server/migrations/0001_init.sql", "\n")
        write(self.root / "Dockerfile", "FROM scratch\n")
        self.data = Path(self.tmp) / "data"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def env(self, plugin=None):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(self.root), CLAUDE_PLUGIN_DATA=str(self.data))
        if plugin:
            env["CLAUDE_PLUGIN_ROOT"] = str(PLUGINS / plugin)
        env.pop("V1RUS_HOST", None)
        return env

    def hook(self, script, event, plugin="v1rus-rust", **env_extra):
        env = self.env(plugin)
        env.update(env_extra)
        proc = subprocess.run([sys.executable, str(script)], input=json.dumps(event), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout) if proc.stdout.strip() else {}


class ScopedRulesTest(Workspace):
    def injected(self, rel):
        """Rule labels every Rust layer injects for an edit of `rel`, each in a fresh session."""
        out = set()
        for plugin in RUST_LAYERS:
            event = {"session_id": "s-%s-%s" % (plugin, rel), "cwd": str(self.root), "hook_event_name": "PreToolUse",
                     "tool_name": "Edit", "tool_input": {"file_path": str(self.root / rel)}}
            result = self.hook(PLUGINS / plugin / "hooks" / "path-rules.py", event, plugin)
            ctx = result.get("hookSpecificOutput", {}).get("additionalContext", "")
            for line in ctx.splitlines():
                if line.startswith("<!-- "):
                    out.add(line[5:].split(" — ")[0])
        return out

    def test_backend_crate(self):
        got = self.injected("crates/server/src/main.rs")
        self.assertIn("v1rus-rust-backend/rules/rust-backend.md", got)
        self.assertIn("v1rus-rust/rules/rust-std.md", got)
        self.assertIn("v1rus-rust/rules/rust.md", got)
        self.assertFalse({"v1rus-rust/rules/rust-cli.md", "v1rus-rust/rules/rust-lib.md",
                          "v1rus-rust-embedded/rules/rust-embedded.md", "v1rus-rust-android/rules/rust-ffi.md"} & got)

    def test_cli_crate(self):
        got = self.injected("crates/tool/src/main.rs")
        self.assertIn("v1rus-rust/rules/rust-cli.md", got)
        self.assertNotIn("v1rus-rust-backend/rules/rust-backend.md", got)

    def test_publishable_lib_only(self):
        self.assertIn("v1rus-rust/rules/rust-lib.md", self.injected("crates/core/src/lib.rs"))
        self.assertNotIn("v1rus-rust/rules/rust-lib.md", self.injected("crates/internal/src/lib.rs"))
        self.assertNotIn("v1rus-rust/rules/rust-lib.md", self.injected("crates/bridge/src/lib.rs"))

    def test_embedded_replaces_std_rules(self):
        got = self.injected("crates/fw/src/main.rs")
        self.assertIn("v1rus-rust-embedded/rules/rust-embedded.md", got)
        self.assertIn("v1rus-rust/rules/rust.md", got)
        self.assertNotIn("v1rus-rust/rules/rust-std.md", got)
        self.assertIn("v1rus-rust-embedded/rules/rust-embedded.md", self.injected("crates/fw/.cargo/config.toml"))

    def test_android_bridge_both_sides(self):
        self.assertIn("v1rus-rust-android/rules/rust-ffi.md", self.injected("crates/bridge/src/lib.rs"))
        self.assertIn("v1rus-rust-android/rules/kotlin-rust-bridge.md", self.injected("android/core/src/main/kotlin/Repo.kt"))
        self.assertNotIn("v1rus-rust-android/rules/kotlin-rust-bridge.md", self.injected("android/app/src/main/kotlin/App.kt"))

    def test_backend_side_files(self):
        self.assertIn("v1rus-rust-backend/rules/sql-migrations.md", self.injected("crates/server/migrations/0001_init.sql"))
        self.assertIn("v1rus-rust-backend/rules/rust-dockerfile.md", self.injected("Dockerfile"))

    def test_no_manifest_no_scoped_rule(self):
        lone = Path(self.tmp) / "lone"
        (lone / ".git").mkdir(parents=True)
        scope = rules.manifest_scope((PLUGINS / "v1rus-rust" / "rules" / "rust-std.md").read_text(encoding="utf-8"))
        self.assertFalse(rules.in_scope(str(lone / "x.rs"), scope, str(lone)))
        self.assertTrue(rules.in_scope(str(lone / "x.rs"), {}, str(lone)))


class SessionStartTest(Workspace):
    def test_reports_profiles_and_layers(self):
        out = self.hook(PLUGINS / "v1rus-rust" / "hooks" / "cargo-hooks.py",
                        {"hook_event_name": "SessionStart", "session_id": "s", "cwd": str(self.root)})
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("- crates/server (server): backend", ctx)
        self.assertIn("- crates/tool (tool): cli", ctx)
        self.assertIn("- crates/core (core-lib): lib", ctx)
        self.assertIn("- crates/internal (internal): plain", ctx)
        self.assertIn("- crates/fw (fw): embedded", ctx)
        self.assertIn("- crates/bridge (bridge): android", ctx)
        for layer in ("v1rus-rust-backend", "v1rus-rust-android", "v1rus-rust-embedded"):
            self.assertIn(layer, ctx)

    def test_silent_without_cargo_project(self):
        empty = Path(self.tmp) / "empty"
        empty.mkdir()
        env = self.env("v1rus-rust")
        env["CLAUDE_PROJECT_DIR"] = str(empty)
        proc = subprocess.run([sys.executable, str(PLUGINS / "v1rus-rust" / "hooks" / "cargo-hooks.py")],
                              input=json.dumps({"hook_event_name": "SessionStart", "cwd": str(empty)}),
                              env=env, stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(proc.stdout, "")


@unittest.skipUnless(shutil.which("cargo"), "cargo not installed")
class CargoFeedbackTest(unittest.TestCase):
    """Real cargo on a dependency-free crate: the stop gate."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp) / "crate"
        (self.root / ".git").mkdir(parents=True)
        write(self.root / "Cargo.toml", package("demo"))
        self.lib = self.root / "src" / "lib.rs"
        self.env = dict(os.environ, CLAUDE_PROJECT_DIR=str(self.root), CLAUDE_PLUGIN_DATA=str(Path(self.tmp) / "data"),
                        CARGO_TARGET_DIR=str(Path(self.tmp) / "target"))
        self.env.pop("V1RUS_RUST_HOOKS", None)
        self.env.pop("V1RUS_MISSION", None)
        self.script = PLUGINS / "v1rus-rust" / "hooks" / "cargo-hooks.py"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, event):
        proc = subprocess.run([sys.executable, str(self.script)], input=json.dumps(event), env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=600)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout) if proc.stdout.strip() else {}

    def edit(self, text):
        write(self.lib, text)
        return self.call({"hook_event_name": "PostToolUse", "session_id": "s", "cwd": str(self.root),
                          "tool_name": "Edit", "tool_input": {"file_path": str(self.lib)}})

    def stop(self):
        return self.call({"hook_event_name": "Stop", "session_id": "s", "cwd": str(self.root), "stop_hook_active": False})

    def test_an_edit_waits_for_nothing_and_the_gate_reports(self):
        self.assertEqual(self.edit("pub fn f() -> u32 { missing }\n"), {})
        self.assertFalse((Path(self.tmp) / "target").exists(), "cargo ran after an edit")
        out = self.stop()
        self.assertEqual(out.get("decision"), "block")
        self.assertIn("error[E0425]", out["reason"])
        self.assertIn("src/lib.rs", out["reason"])

    def test_a_mission_session_leaves_it_to_the_runner(self):
        self.env["V1RUS_MISSION"] = "demo"
        self.edit("pub fn f() -> u32 { missing }\n")
        self.assertEqual(self.stop(), {})

    def test_non_rust_file_is_ignored(self):
        out = self.call({"hook_event_name": "PostToolUse", "session_id": "s", "cwd": str(self.root),
                         "tool_name": "Edit", "tool_input": {"file_path": str(self.root / "README.md")}})
        self.assertEqual(out, {})
        self.assertEqual(self.stop(), {})

    def test_gate_blocks_failing_test_once_then_releases(self):
        self.edit("pub fn f() -> u32 { 1 }\n#[cfg(test)]\nmod t { #[test] fn fails() { assert_eq!(super::f(), 2); } }\n")
        out = self.stop()
        self.assertEqual(out.get("decision"), "block")
        self.assertIn("fails", out["reason"])
        self.assertEqual(self.stop(), {}, "stopping again without an edit releases the gate")
        self.assertEqual(self.stop(), {}, "state cleared")

    def test_gate_blocks_clippy_then_green_after_fix(self):
        self.edit("pub fn f(v: &Vec<u32>) -> usize { v.len() }\n")
        out = self.stop()
        self.assertEqual(out.get("decision"), "block")
        self.assertIn("clippy", out["reason"])
        self.edit("pub fn f(v: &[u32]) -> usize { v.len() }\n")
        self.assertEqual(self.stop(), {})

    def test_shell_write_after_block_reruns_gate(self):
        self.edit("pub fn f(v: &Vec<u32>) -> usize { v.len() }\n")
        self.assertEqual(self.stop().get("decision"), "block")
        time.sleep(0.05)
        write(self.lib, "pub fn f(v: &Vec<u8>) -> usize { v.len() }\n")    # e.g. sed -i: no Edit hook fired
        out = self.stop()
        self.assertEqual(out.get("decision"), "block", "a changed file must be re-checked, not released")
        self.assertIn("clippy", out["reason"])

    def test_disabled_by_env(self):
        self.env["V1RUS_RUST_HOOKS"] = "0"
        self.assertEqual(self.edit("pub fn f() -> u32 { missing }\n"), {})
        self.assertEqual(self.stop(), {})


if __name__ == "__main__":
    unittest.main()
