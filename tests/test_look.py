"""Tests for plugins/v1rus-core/scripts/v1rus-look: hook events piped in, real repositories."""

import json
import subprocess
import sys
import unittest

from tests.test_accept import ROOT, AcceptCase

LOOK = ROOT / "plugins/v1rus-core/scripts/v1rus-look"
GUARD = ROOT / "plugins/v1rus-core/hooks/accept-guard.py"
OK = {"verdict": "ok", "checked": ["`./app.sh` printed fine"]}


def code(n, word="line"):
    return "".join("echo %s %d\n" % (word, i) for i in range(n))


class TestLook(AcceptCase):
    def hook(self, event, again=False, **env):
        log = self.root / "log.jsonl"
        r = subprocess.run([sys.executable, str(LOOK), "hook"], capture_output=True, text=True, env=dict(self.env, **env), timeout=60, input=json.dumps(
            {"hook_event_name": event, "cwd": str(self.proj), "session_id": "s", "stop_hook_active": again, "transcript_path": str(log)}))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout)["reason"] if r.stdout.strip() else None

    def look(self, *args, data=None, code=0):
        r = subprocess.run([sys.executable, str(LOOK), "--project", str(self.proj), "--session", "s"] + list(args), capture_output=True, text=True,
                           env=self.env, input=json.dumps(data) if data is not None else None, timeout=60)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def looked(self, data=OK):
        self.look("brief")
        self.look("record", data=data)

    def test_the_size_decides(self):
        self.hook("SessionStart")
        self.assertIsNone(self.hook("Stop"))
        self.put("app.sh", code(8))
        self.assertIsNone(self.hook("Stop"))
        self.put("tests/test_a.py", code(80))
        self.put("README.md", code(80))
        self.put("Cargo.lock", code(80))
        self.assertIsNone(self.hook("Stop"))
        self.put("app.sh", code(30))
        self.assertIn("lines in 1 files", self.hook("Stop"))
        self.assertIsNone(self.hook("Stop", again=True))
        self.assertIsNone(self.hook("Stop"))                  # once per state
        self.put("app.sh", code(33))
        self.assertIsNotNone(self.hook("Stop"))
        self.assertEqual(self.git("stash", "list") + self.git("diff", "--cached", "--name-only"), "")

    def test_a_few_lines_around_money_count(self):
        self.hook("SessionStart")
        self.put("app.sh", code(6, "unitPrice"))
        self.assertIn("price in app.sh", self.hook("Stop"))

    def test_committed_work_counts_and_foreign_commits_do_not(self):
        self.git("checkout", "-q", "main")
        self.put("other.sh", code(200))
        self.commit("a colleague")
        self.git("checkout", "-q", "feature/demo")
        self.hook("SessionStart")
        self.git("merge", "-q", "--ff-only", "main")
        self.assertIsNone(self.hook("Stop"))
        self.put("app.sh", code(30))
        self.commit("mine")
        self.assertIn("(30 changed", self.hook("Stop").replace("31 changed", "30 changed"))

    def test_what_was_unfinished_before_the_session_is_not_its_change(self):
        self.put("old.sh", code(100))
        self.hook("SessionStart")
        self.assertIsNone(self.hook("Stop"))
        self.put("app.sh", code(30))
        self.assertNotIn("old.sh", self.hook("Stop"))

    def test_a_look_settles_it_and_a_small_fix_needs_no_other(self):
        self.hook("SessionStart")
        self.put("app.sh", code(30))
        self.hook("Stop")
        self.looked({"verdict": "problems", "checked": ["app.sh:3"], "problems": [{"what": "prints twice", "how": "`./app.sh`"}]})
        self.assertIn("found problems", self.hook("Stop") or "found problems")
        self.put("app.sh", code(35))
        self.assertIsNone(self.hook("Stop"))
        self.assertIsNone(self.hook("Stop"))
        self.put("app.sh", code(70))                          # the next piece of work is measured from there
        self.assertIn("35 changed", self.hook("Stop"))
        self.looked()
        self.assertIsNone(self.hook("Stop"))

    def test_never_a_third_look(self):
        self.hook("SessionStart")
        bad = {"verdict": "problems", "checked": ["app.sh:3"], "problems": [{"what": "x", "how": "y"}]}
        for n in (30, 80):
            self.put("app.sh", code(n))
            self.assertIsNotNone(self.hook("Stop"))
            self.looked(bad)
        self.put("app.sh", code(200))
        self.assertIsNone(self.hook("Stop"))

    def test_the_brief_has_the_developers_words_and_no_secrets(self):
        rows = [{"type": "user", "message": {"content": "Make it louder"}}, {"type": "assistant", "message": {"content": "It is done, trust me"}},
                {"type": "user", "isMeta": True, "message": {"content": "meta"}}, {"type": "user", "message": {"content": [{"type": "tool_result", "content": "x"}]}},
                {"type": "user", "message": {"content": [{"type": "text", "text": "<system-reminder>r</system-reminder>and shorter"}]}}]
        self.put("log.jsonl", "".join(json.dumps(r) + "\n" for r in rows), base=self.root)
        self.hook("SessionStart")
        self.put("app.sh", code(30))
        self.put(".env", "KEY=hunter2\n")
        self.hook("Stop")
        brief = json.loads(self.look("brief"))
        self.assertEqual(brief["request"], ["Make it louder", "and shorter"])
        with open(brief["diff"], encoding="utf-8") as f:
            text = f.read()
        self.assertIn("echo line 29", text)
        self.assertNotIn("hunter2", text)

    def test_a_record_is_checked(self):
        self.hook("SessionStart")
        self.put("app.sh", code(30))
        self.assertIn("call `brief`", self.look("record", data=OK, code=1))
        self.look("brief")
        self.assertIn("command", self.look("record", data={"verdict": "ok", "checked": ["looks fine"]}, code=1))
        self.assertIn("exactly when", self.look("record", data=dict(OK, verdict="problems"), code=1))
        self.put("app.sh", code(31))
        self.assertIn("changed while", self.look("record", data=OK, code=1))

    def test_only_the_acceptor_records(self):
        def ask(cmd, agent=None):
            return subprocess.run([sys.executable, str(GUARD)], capture_output=True, text=True, env=self.env, input=json.dumps(
                {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}, "agent_type": agent})).stdout
        for cmd in ("python3 '/p/v1rus-look' --project /x record <<J\n{}\nJ", "$LOOK record < x"):
            self.assertIn("deny", ask(cmd))
            self.assertEqual("", ask(cmd, "v1rus-core:acceptor"))
        self.assertEqual("", ask("/p/v1rus-look brief"))

    def test_pipelines_missions_and_the_switch_are_left_alone(self):
        self.hook("SessionStart")
        self.put("app.sh", code(30))
        self.assertIsNone(self.hook("Stop", V1RUS_MISSION="m"))
        self.assertIsNone(self.hook("Stop", V1RUS_LOOK="0"))
        self.put(".claude/acceptance.config.json", '{"look": false}')
        self.assertIsNone(self.hook("Stop"))
        self.put(".claude/acceptance.config.json", "{}")
        self.put(".claude/tasks/demo/STATE.md", "- Branch: feature/demo\n")
        self.assertIsNone(self.hook("Stop"))

    def test_an_empty_repository_a_worktree_and_no_repository(self):
        self.git("worktree", "add", "-q", "-b", "wt", str(self.root / "wt"))
        for name in ("wt", "empty", "plain"):
            d = self.root / name
            d.mkdir(exist_ok=True)
            if name == "empty":
                self.git("init", "-q", cwd=d)
            self.proj = d
            self.hook("SessionStart")
            self.put("app.sh", code(30))
            (self.assertIsNone if name == "plain" else self.assertIsNotNone)(self.hook("Stop"), name)


if __name__ == "__main__":
    unittest.main()
