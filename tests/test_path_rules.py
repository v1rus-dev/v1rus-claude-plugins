"""path-rules.py on shell commands, and the mission guard on shell writes to the plan files."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGINS = ROOT / "plugins"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rules = load("path_rules", PLUGINS / "v1rus-core" / "hooks" / "path-rules.py")
mission_hooks = load("mission_hooks", PLUGINS / "v1rus-core" / "hooks" / "mission-hooks.py")


class ShellPathsTest(unittest.TestCase):
    def test_reading_commands_give_no_paths(self):
        for cmd in ("grep -rn foo src/A.kt", "cat build.gradle.kts | head", "./gradlew test 2>&1 | tail",
                    "ls app/src >/dev/null", "git diff -- A.kt"):
            self.assertEqual(rules.shell_paths(cmd), [], cmd)

    def test_writing_commands_give_their_paths(self):
        cases = {
            "cat > app/src/A.kt <<'EOF'\nclass A\nEOF": "app/src/A.kt",
            "sed -i 's/a/b/' gradle/libs.versions.toml": "gradle/libs.versions.toml",
            "python3 - <<'EOF'\np = 'core/src/B.kt'\nEOF": "core/src/B.kt",
            "cp /tmp/x ./app/AndroidManifest.xml": "app/AndroidManifest.xml",
            "echo x >> Makefile": "Makefile",
            "cp /tmp/ci.yml ./.github/workflows/ci.yml": ".github/workflows/ci.yml",
        }
        for cmd, path in cases.items():
            self.assertIn(path, rules.shell_paths(cmd), cmd)

    def test_variables_are_expanded(self):
        cmd = 'F=shared/feature/home/src; mkdir -p $F/ui && cat > ${F}/ui/Home.kt <<EOF\nEOF'
        self.assertIn("shared/feature/home/src/ui/Home.kt", rules.shell_paths(cmd))
        self.assertTrue(rules.matches("shared/feature/home/src/ui/Home.kt", ["**/feature/**/*.kt"]))


class HookRunTest(unittest.TestCase):
    def run_hook(self, plugin, session, command):
        env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(PLUGINS / plugin), CLAUDE_PLUGIN_DATA=self.data)
        event = {"session_id": session, "cwd": "/p", "tool_name": "Bash", "tool_input": {"command": command}}
        out = subprocess.run([sys.executable, str(PLUGINS / plugin / "hooks" / "path-rules.py")],
                             input=json.dumps(event), capture_output=True, text=True, env=env, check=True).stdout
        return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else ""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_shell_write_injects_the_rule_once(self):
        cmd = "cat > core/src/A.kt <<'EOF'\nclass A\nEOF"
        self.assertIn("kotlin-style.md", self.run_hook("v1rus-kotlin", "s1", cmd))
        self.assertEqual(self.run_hook("v1rus-kotlin", "s1", cmd), "")

    def test_a_shell_read_injects_nothing(self):
        self.assertEqual(self.run_hook("v1rus-kotlin", "s2", "cat core/src/A.kt"), "")


class MissionShellGuardTest(unittest.TestCase):
    def test_writes_are_caught(self):
        for cmd in ("echo x > .claude/tasks/d/mission.json",
                    "sed -i 's/a/b/' .claude/tasks/d/mission.json",
                    "python3 - <<'EOF'\nimport json\njson.dump({}, open('.claude/tasks/d/mission.json', 'w'))\nEOF",
                    "python3 -c \"from pathlib import Path; Path('.claude/tasks/d/mission.json').write_text('{}')\"",
                    "cp /tmp/m .claude/tasks/d/mission.json",
                    "tee -a .claude/tasks/d/mission.json < x"):
            self.assertTrue(mission_hooks.shell_writes(cmd, "mission.json"), cmd)

    def test_reads_pass(self):
        for cmd in ("cat .claude/tasks/d/mission.json | python3 -c 'import json,sys; json.load(sys.stdin)'",
                    "python3 -c \"print(open('mission.json').read())\"",
                    "echo x > .claude/tasks/d/progress.md; cat mission.json",
                    "cp .claude/tasks/d/mission.json /tmp/m",
                    "python3 - <<'EOF'\nimport json\nd = json.load(open('.claude/tasks/d/mission.json'))\n"
                    "json.dump(d['steps'][:2], open('.claude/tasks/d/runtime/split.json', 'w'))\nEOF"):
            self.assertFalse(mission_hooks.shell_writes(cmd, "mission.json"), cmd)


if __name__ == "__main__":
    unittest.main()
