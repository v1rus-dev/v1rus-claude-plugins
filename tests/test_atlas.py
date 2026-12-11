"""Tests for the atlas data generator (atlas/). Run: python3 -m unittest discover -s tests"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "atlas"))

from atlasgen import frontmatter  # noqa: E402
from atlasgen.history import build_history, diff  # noqa: E402
from atlasgen.model import build_snapshot  # noqa: E402
from atlasgen.tree import GitTree, WorkTree  # noqa: E402

META = json.loads((ROOT / "atlas/meta.json").read_text(encoding="utf-8"))
GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")


class FrontmatterTest(unittest.TestCase):
    def test_scalars_blocks_and_lists(self):
        fm = frontmatter.parse(
            "---\n"
            "name: demo\n"
            "description: |-\n  First line\n  second line\n"
            "folded: >\n  a\n  b\n"
            "paths:\n  - \"**/*.kt\"\n  - '**/*.kts'\n"
            "tools: Read, Grep\n"
            "inline: [a, \"b\"]\n"
            "nested:\n  key: value\n"
            "---\nbody\n")
        self.assertEqual(fm["name"], "demo")
        self.assertEqual(fm["description"], "First line\nsecond line")
        self.assertEqual(fm["folded"], "a b")
        self.assertEqual(fm["paths"], ["**/*.kt", "**/*.kts"])
        self.assertEqual(frontmatter.as_list(fm["tools"]), ["Read", "Grep"])
        self.assertEqual(fm["inline"], ["a", "b"])
        self.assertEqual(fm["nested"], {"key": "value"})

    def test_no_frontmatter(self):
        self.assertEqual(frontmatter.parse("# Title\ntext"), {})
        self.assertEqual(frontmatter.first_heading("---\na: b\n---\n\n# Rules\n"), "Rules")


class Fixture:
    """A throwaway marketplace on disk, optionally a git repository."""

    def __init__(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.market = []

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def plugin(self, name, version="1.0.0", deps=(), listed=True):
        self.write("plugins/%s/.claude-plugin/plugin.json" % name,
                   json.dumps({"name": name, "version": version, "description": name + " plugin",
                               "dependencies": list(deps)}))
        if listed and name not in [m["name"] for m in self.market]:
            self.market.append({"name": name, "source": "./plugins/" + name, "category": "x"})
        self.write(".claude-plugin/marketplace.json", json.dumps({"name": "m", "plugins": self.market}))

    def git(self, *args):
        subprocess.run(["git", *args], cwd=str(self.root), check=True, capture_output=True, env=GIT_ENV)

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def close(self):
        shutil.rmtree(str(self.root))


class ExtractTest(unittest.TestCase):
    def setUp(self):
        self.f = Fixture()

    def tearDown(self):
        self.f.close()

    def full_plugin(self):
        f = self.f
        f.plugin("core")
        f.plugin("lang", deps=["core"])
        f.plugin("ui", deps=["lang", "core"])
        f.write("plugins/core/skills/check/SKILL.md", "---\nname: check\ndescription: |-\n  Verify\n  it.\n---\n")
        f.write("plugins/core/skills/check/references/more.md", "x")
        f.write("plugins/core/agents/planner.md", "---\nname: planner\ndescription: Plans.\ntools: Read, Grep\nmodel: opus\n---\n")
        f.write("plugins/core/commands/feature.md", "---\ndescription: Build it\nargument-hint: [task, or nothing]\n---\nRun `runner`.\n")
        f.write("plugins/core/rules/README.md", "# About rules\n")
        f.write("plugins/core/hooks/charter.md", "# Charter\n## Hard rules\n## Style\n")
        f.write("plugins/core/hooks/guard.py", '#!/usr/bin/env python3\n"""PreToolUse hook: guard things.\n\nMore."""\n')
        f.write("plugins/core/hooks/idle.py", "# not wired\n")
        f.write("plugins/core/hooks/hooks.json", json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "timeout": 5,
                                           "command": "python3 \"${CLAUDE_PLUGIN_ROOT}/hooks/guard.py\""}]}]}}))
        f.write("plugins/core/scripts/runner", "#!/bin/sh\n# Drive the runner.\n")
        f.write("plugins/core/README.md", "# core\n")
        f.write("plugins/lang/rules/style.md", "---\npaths:\n  - \"**/*.kt\"\n---\n# Kotlin style\n")
        f.write("plugins/lang/rules/build.md", "---\npaths: [\"*.gradle\", *.kts]\n---\n# Build\n")
        f.write("plugins/lang/rules/flat.md", "---\npaths:\n- \"**/*.go\"\n---\n# Column-0 list\n")
        f.write("plugins/lang/agents/free.md", "---\nname: free\ndescription: \"Say \\\"hi\\\"\"\n---\n")
        f.write("scripts/check.py", '"""Consistency checks."""\n')
        f.write(".githooks/pre-commit", "#!/bin/sh\n# Pre-commit gate.\npython3 scripts/check.py\n")

    def test_components(self):
        self.full_plugin()
        s = build_snapshot(WorkTree(self.f.root), META)
        self.assertEqual(s["problems"], [])
        core = s["plugins"]["core"]
        c = core["components"]
        self.assertEqual(core["unclaimed"], [])
        self.assertEqual(c["skills"][0]["description"], "Verify it.")
        self.assertEqual(c["skills"][0]["files"], ["references/more.md"])
        self.assertEqual(c["agents"][0]["tools"], ["Read", "Grep"])
        self.assertEqual(c["agents"][0]["model"], "opus")
        self.assertEqual(c["commands"][0]["argumentHint"], "[task, or nothing]")
        self.assertEqual(c["rules"], [])  # rules/README.md is documentation
        self.assertIn("rules/README.md", c["docs"])
        self.assertEqual(c["charter"]["sections"], ["Hard rules", "Style"])
        self.assertEqual(c["hooks"]["wiring"], [{"event": "PreToolUse", "matcher": "Bash", "script": "guard.py",
                                                 "type": "command", "timeout": 5}])
        scripts = {x["name"]: x for x in c["hooks"]["scripts"]}
        self.assertTrue(scripts["guard.py"]["wired"])
        self.assertEqual(scripts["guard.py"]["summary"], "PreToolUse hook: guard things.")
        self.assertEqual(scripts["guard.py"]["events"], ["PreToolUse"])
        self.assertFalse(scripts["idle.py"]["wired"])
        self.assertEqual(c["scripts"][0]["summary"], "Drive the runner.")
        self.assertEqual(c["scripts"][0]["referencedBy"], ["commands/feature.md"])
        rules = {r["id"]: r for r in s["plugins"]["lang"]["components"]["rules"]}
        self.assertEqual(rules["style"]["paths"], ["**/*.kt"])
        self.assertEqual(rules["style"]["title"], "Kotlin style")
        self.assertEqual(rules["build"]["paths"], ["*.gradle", "*.kts"])
        self.assertEqual(rules["flat"]["paths"], ["**/*.go"])
        free = s["plugins"]["lang"]["components"]["agents"][0]
        self.assertNotIn("tools", free)  # no `tools:` = inherits all, not "none"
        self.assertEqual(free["description"], 'Say "hi"')
        tools = {t["path"]: t for t in s["tooling"]}
        self.assertEqual(tools["scripts/check.py"]["mentionedBy"], [".githooks/pre-commit"])
        self.assertEqual(tools[".githooks/pre-commit"]["lang"], "shell")

    def test_layers_use_longest_dependency_path(self):
        self.full_plugin()
        s = build_snapshot(WorkTree(self.f.root), META)
        self.assertEqual({p: v["depth"] for p, v in s["plugins"].items()}, {"core": 0, "lang": 1, "ui": 2})
        self.assertEqual([(l["id"], l["plugins"]) for l in s["layers"]],
                         [("core", ["core"]), ("languages", ["lang"]), ("frameworks", ["ui"])])

    def test_unknown_files_and_problems_are_reported(self):
        f = self.f
        f.plugin("core")
        f.plugin("stray", deps=["missing"], listed=False)
        f.write("plugins/core/skills/empty/notes.md", "no SKILL.md here")
        f.write("plugins/core/widgets/thing.yaml", "new kind of component")
        f.write("plugins/core/rules/comma.md", "---\npaths: \"*.kt, *.kts\"\n---\n# Comma\n")
        f.write("plugins/core/hooks/hooks.json", json.dumps({"hooks": {"SessionStart": [
            {"hooks": [{"type": "command", "command": "python3 \"${CLAUDE_PLUGIN_ROOT}/hooks/gone.py\""}]}]}}))
        f.write("plugins/README.md", "loose file")
        s = build_snapshot(WorkTree(f.root), META)
        self.assertEqual(s["plugins"]["core"]["unclaimed"], ["widgets/thing.yaml"])
        text = "\n".join(s["problems"])
        self.assertIn("skills/empty/SKILL.md: missing", text)
        self.assertIn("stray depends on unknown plugin missing", text)
        self.assertIn("plugins/stray: not listed", text)
        self.assertIn("rules/comma.md: no `paths:` list path-rules.py can read", text)
        self.assertIn("runs hooks/gone.py, which does not exist", text)
        self.assertIn("plugins/README.md: a file directly in plugins/", text)


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.f = Fixture()
        self.f.git("init", "-q")

    def tearDown(self):
        self.f.close()

    def test_timeline_diffs_and_reuse(self):
        f = self.f
        f.plugin("core")
        f.write("plugins/core/skills/a/SKILL.md", "---\nname: a\ndescription: A\n---\n")
        f.commit("start")
        f.write("plugins/core/skills/b/SKILL.md", "---\nname: b\ndescription: B\n---\n")
        f.write("plugins/core/skills/a/SKILL.md", "---\nname: a\ndescription: A changed\n---\n")
        f.plugin("core", version="1.1.0")
        f.commit("add b")
        f.write("NOTES.md", "outside the harness")
        f.commit("docs only")
        f.plugin("lang", deps=["core"])
        f.commit("add lang")

        h = build_history(f.root, META)
        tl = h["timeline"]
        self.assertEqual([e["subject"] for e in tl], ["start", "add b", "docs only", "add lang"])
        self.assertEqual(len(h["snapshots"]), 3)
        self.assertEqual(tl[0]["changes"]["added"], ["core"])
        core = tl[1]["changes"]["plugins"]["core"]
        self.assertEqual(core["version"], ["1.0.0", "1.1.0"])
        self.assertEqual(core["skills"], {"added": ["b"], "removed": [], "modified": ["a"]})
        self.assertIsNone(tl[2]["changes"])
        self.assertEqual(tl[2]["state"], tl[1]["state"])
        self.assertEqual(tl[3]["changes"]["added"], ["lang"])
        self.assertNotIn("ref", h["snapshots"][tl[3]["state"]])

    def test_diff_sees_every_component_and_skill_files(self):
        f = self.f
        f.plugin("core")
        f.write("plugins/core/skills/a/SKILL.md", "---\nname: a\ndescription: A\n---\n")
        f.write("plugins/core/skills/a/references/r.md", "one")
        f.write("plugins/core/scripts/runner", "#!/bin/sh\n# Runner.\n")
        f.write("plugins/core/hooks/g.py", "# guard\n")
        f.write("plugins/core/hooks/hooks.json", json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 hooks/g.py"}]}]}}))
        f.write("plugins/core/references/ф.md", "non-ascii name")
        f.commit("start")
        f.write("plugins/core/skills/a/references/r.md", "two")
        f.write("plugins/core/scripts/runner", "#!/bin/sh\n# Runner v2.\n")
        f.write("plugins/core/hooks/hooks.json", json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "Edit", "hooks": [{"type": "command", "command": "python3 hooks/g.py"}]}]}}))
        f.commit("edit internals")
        h = build_history(f.root, META)
        ch = h["timeline"][1]["changes"]["plugins"]["core"]
        self.assertEqual(ch["skills"]["modified"], ["a"])
        self.assertEqual(ch["scripts"]["modified"], ["scripts/runner"])
        self.assertEqual(len(ch["hooks.wiring"]["added"]), 1)
        self.assertEqual(len(ch["hooks.wiring"]["removed"]), 1)
        self.assertNotIn("docs", ch)
        first = h["snapshots"][h["timeline"][0]["state"]]
        self.assertIn("references/ф.md", first["plugins"]["core"]["components"]["docs"])

    def test_work_tree_ignores_untracked_ignored_files(self):
        f = self.f
        f.plugin("core")
        f.write(".gitignore", "*.swp\n")
        f.write("plugins/core/notes.swp", "editor junk")
        s = build_snapshot(WorkTree(f.root), META)
        self.assertEqual(s["plugins"]["core"]["unclaimed"], [])

    def test_git_tree_matches_work_tree(self):
        f = self.f
        f.plugin("core")
        f.write("plugins/core/agents/x.md", "---\nname: x\ndescription: d\n---\n")
        f.commit("one")
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(f.root), capture_output=True,
                              text=True).stdout.strip()
        with GitTree(f.root, head) as gt:
            a = build_snapshot(gt, META)
        b = build_snapshot(WorkTree(f.root), META)
        self.assertEqual(a["plugins"], b["plugins"])

    def test_diff_against_empty(self):
        self.assertEqual(diff(None, None), {"added": [], "removed": [], "plugins": {}})


class RepositoryCoverageTest(unittest.TestCase):
    """The atlas cannot silently fall behind the harness: every plugin file must be understood."""

    def test_every_plugin_file_is_claimed_and_no_problems(self):
        s = build_snapshot(WorkTree(ROOT), META)
        unclaimed = ["%s/%s" % (p["dir"], f) for p in s["plugins"].values() for f in p["unclaimed"]]
        self.assertEqual(unclaimed, [], "teach atlas/atlasgen/extract.py about these files")
        self.assertEqual(s["problems"], [])
        self.assertTrue(all(p["listed"] for p in s["plugins"].values()))
        for depth in {p["depth"] for p in s["plugins"].values()}:
            self.assertIn(str(depth), META["layers"], "atlas/meta.json has no title for layer %d" % depth)


if __name__ == "__main__":
    unittest.main()
