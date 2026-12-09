"""Tests for scripts/check-plugins.py checks (description, agent refs). Run: python3 -m unittest discover -s tests"""
import importlib.util
import json
import pathlib
import shutil
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts/check-plugins.py"


def load():
    spec = importlib.util.spec_from_file_location("check_plugins", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class CheckPluginsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.m = load()
        self.m.ROOT = self.tmp
        self.m.PLUGINS = self.tmp / "plugins"
        self.plugins = {}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def plugin(self, name, deps=(), agents=(), md=None):
        p = self.tmp / "plugins" / name
        (p / "agents").mkdir(parents=True)
        for a in agents:
            (p / "agents" / (a + ".md")).write_text("---\nname: %s\ndescription: x\n---\nbody\n" % a)
        if md:
            (p / "README.md").write_text(md)
        (p / ".claude-plugin").mkdir()
        (p / ".claude-plugin/plugin.json").write_text(json.dumps({"name": name, "version": "1.0.0", "dependencies": list(deps)}))
        self.plugins[name] = {"name": name, "dependencies": list(deps)}

    def test_empty_description_detected(self):
        e = self.m.description_empty
        self.assertTrue(e("name: a\ndescription:"))
        self.assertTrue(e('name: a\ndescription: ""'))
        self.assertTrue(e("name: a\ndescription: |-\nmodel: x"))
        self.assertFalse(e("name: a\ndescription: Does things"))
        self.assertFalse(e("name: a\ndescription: |-\n  Does things\nmodel: x"))

    def test_empty_agent_description_is_error(self):
        self.plugin("v1rus-a")
        (self.tmp / "plugins/v1rus-a/agents/bad.md").write_text("---\nname: bad\ndescription:\n---\nbody\n")
        self.m.check_plugin(self.tmp / "plugins/v1rus-a", {})
        self.assertTrue(any("description is empty" in e for e in self.m.errors), self.m.errors)

    def test_undefined_agent_warns_unless_optional(self):
        self.plugin("v1rus-core", agents=["code-reviewer"], md="Use `code-reviewer`.\n")
        self.plugin("v1rus-x", deps=["v1rus-core"], md="Use `code-reviewer` and `perf-expert`.\nAlso `ghost-expert` if installed.\n")
        self.m.check_agent_refs(self.plugins)
        self.assertEqual(len(self.m.warnings), 1, self.m.warnings)
        self.assertIn("perf-expert", self.m.warnings[0])

    def test_dependency_chain_is_transitive(self):
        self.plugin("c")
        self.plugin("b", deps=["c"])
        self.plugin("a", deps=["b"])
        self.assertEqual(self.m.dependency_chain("a", self.plugins), {"a", "b", "c"})

    def hook(self, name, body):
        d = self.tmp / "plugins" / name / "hooks"
        d.mkdir(parents=True, exist_ok=True)
        (d / "path-rules.py").write_text(body)

    def test_path_rules_copies_must_match_core(self):
        self.plugin("v1rus-core")
        self.plugin("v1rus-a")
        self.plugin("v1rus-b")
        self.hook("v1rus-core", "x = 1\n")
        self.hook("v1rus-a", "x = 1\n")
        self.hook("v1rus-b", "x = 2\n")
        self.m.check_path_rules_copies(self.plugins)
        self.assertEqual(len(self.m.errors), 1, self.m.errors)
        self.assertIn("v1rus-b", self.m.errors[0])

    def test_long_description_warns(self):
        self.plugin("v1rus-a")
        (self.tmp / "plugins/v1rus-a/agents/long.md").write_text("---\nname: long\ndescription: |-\n  %s\n  %s\n---\nbody\n" % ("a" * 200, "b" * 200))
        self.m.check_plugin(self.tmp / "plugins/v1rus-a", {})
        self.assertTrue(any("long.md: description is 401 chars" in w for w in self.m.warnings), self.m.warnings)

    def test_short_description_is_quiet(self):
        self.plugin("v1rus-a", agents=["short"])
        self.m.check_plugin(self.tmp / "plugins/v1rus-a", {})
        self.assertFalse(any("budget" in w for w in self.m.warnings), self.m.warnings)

    def test_reference_to_retired_component_is_error(self):
        self.plugin("v1rus-a", md="Run `old-agent`, not old-agent-v2 or `my-old-agent`.\n")
        self.m.RETIRED = {"old-agent"}
        self.m.check_retired(self.plugins)
        self.assertEqual(len(self.m.errors), 1, self.m.errors)
        self.assertIn("README.md:1", self.m.errors[0])


if __name__ == "__main__":
    unittest.main()
