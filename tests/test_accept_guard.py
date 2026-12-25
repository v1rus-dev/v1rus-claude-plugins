"""Tests for plugins/v1rus-core/hooks/accept-guard.py: events piped in, real repositories."""

import json
import subprocess
import sys
import unittest

from tests.test_accept import ROOT, AcceptCase, command

HOOK = ROOT / "plugins/v1rus-core/hooks/accept-guard.py"
ACCEPTOR = "v1rus-core:acceptor"


class TestAcceptGuard(AcceptCase):
    def hook(self, event, tool=None, agent=None, mission=False, **data):
        e = {"hook_event_name": event, "cwd": str(self.proj), "session_id": "s"}
        if tool:
            e.update(tool_name=tool, tool_input=data, agent_type=agent)
        env = dict(self.env, V1RUS_MISSION="demo") if mission else self.env
        r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(e), capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout.strip() else None

    def decision(self, cmd, **kw):
        out = self.hook("PreToolUse", "Bash", command=cmd, **kw)
        return out and out["hookSpecificOutput"]["permissionDecision"]

    def test_only_the_acceptor_records(self):
        for cmd in ('python3 "/p/scripts/v1rus-accept" record demo final <<J\n{}\nJ', "$ACCEPT record demo nearby < x.json",
                    'ACCEPT="python3 /p/v1rus-accept"; $ACCEPT record demo full', "/p/v1rus-accept --project /x record demo final",
                    "python3 '/p/v1rus-accept' 'record' demo final", "/p/v1rus-accept --project=/x record demo final",
                    '/p/v1rus-accept --project "/a b" record demo final', "/p/v1rus-accept --project $(pwd) record demo final",
                    "/p/v1rus-accept \\\n  record demo final", 'A=/p/v1rus-accept; "$A" record demo final'):
            with self.subTest(cmd):
                self.assertEqual(self.decision(cmd), "deny")
                self.assertEqual(self.decision(cmd, agent="v1rus-core:implementer"), "deny")
                self.assertEqual(self.decision(cmd, agent="acceptor"), "deny")
                self.assertIsNone(self.decision(cmd, agent=ACCEPTOR))

    def test_the_developers_decisions_are_asked(self):
        for cmd in ("/p/v1rus-accept answer demo AC-1 ok", "/p/v1rus-accept approve demo"):
            with self.subTest(cmd):
                self.assertEqual(self.decision(cmd), "ask")
                self.assertEqual(self.decision(cmd, mission=True), "deny")
                self.assertEqual(self.decision(cmd, agent=ACCEPTOR), "deny")

    def test_other_commands_pass(self):
        for cmd in ("/p/v1rus-accept run demo", "/p/v1rus-accept report demo --blocked 'no approve yet'", "git commit -m 'accept record changes'",
                    "cat .claude/reports/demo/reviews/final.json", "ls .claude/reports/demo/runs/ 2>/dev/null",
                    "cp t.sh .claude/reports/demo/disposable/t.sh", "cp .claude/reports/demo/runs/x/a.log /tmp/a.log"):
            with self.subTest(cmd):
                self.assertIsNone(self.decision(cmd))

    def test_records_are_not_written_by_hand(self):
        for cmd in ("echo '{}' > .claude/reports/demo/reviews/final.json", "sed -i s/a/b/ .claude/reports/demo/finish.json",
                    "rm .claude/reports/demo/runs/x/result.json", "cp x cfg/v1rus/approved.json"):
            with self.subTest(cmd):
                self.assertEqual(self.decision(cmd, agent=ACCEPTOR), "deny")
        out = self.hook("PreToolUse", "Write", file_path=str(self.home / "reviews/final.json"), content="{}")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIsNone(self.hook("PreToolUse", "Write", file_path=str(self.home / "disposable/t.sh"), content=""))

    def coded(self):
        self.start([command()])
        self.work()
        self.put(".claude/tasks/demo/STATE.md", "# State\n\n- Branch: feature/demo\n- [x] development\n")
        self.commit("state")

    def test_an_unfinished_task_is_named_once_per_state(self):
        self.coded()
        self.assertIn("demo", self.hook("Stop")["reason"])
        self.assertIsNone(self.hook("Stop"))
        self.work("echo fine  # more\n")
        self.assertIsNotNone(self.hook("Stop"))
        self.assertIn("not accepted", self.hook("SessionStart")["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.hook("Stop", mission=True))

    def test_finished_or_blocked_tasks_are_quiet(self):
        self.coded()
        self.accept("run", code=0)
        self.accepted()
        self.assertIsNone(self.hook("Stop"))
        self.work("echo changed\n")
        self.accept("report", "--blocked", "no way", code=0)
        self.assertIsNone(self.hook("Stop"))

    def test_another_branch_is_not_reminded(self):
        self.coded()
        self.git("checkout", "-q", "-b", "other")
        self.assertIsNone(self.hook("Stop"))
        self.assertIsNone(self.hook("SessionStart"))

    def test_rubbish_is_silent(self):
        r = subprocess.run([sys.executable, str(HOOK)], input="{", capture_output=True, text=True, env=self.env)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
