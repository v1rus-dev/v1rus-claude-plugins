"""Outside programs connected to v1rus-accept."""

import json
import sys
import unittest

from tests.test_accept import command, scenario
from tests.test_accept_report import NEW, OLD, PictureCase, shot

TRACKER = '''import json, sys
e = json.load(sys.stdin)
open(%r, "a").write(json.dumps(dict(e, argv=sys.argv[1])) + "\\n")
print(json.dumps({"id": "T-" + e.get("key", "")[:4], "url": "http://localhost/x"}))
'''


class TestAdapters(PictureCase):
    def setUp(self):
        super().setUp()
        self.log = self.root / "events.jsonl"

    def connect(self, code=None, capabilities=("tracker", "show"), **more):
        program = self.put("adapter.py", code or TRACKER % str(self.log), base=self.root)
        cmd = "%s %s" % (sys.executable, program)
        self.put("cfg/v1rus/adapters.json", json.dumps({c: dict({"command": cmd}, **more) if more else cmd for c in capabilities}), base=self.root)
        return cmd

    def events(self, capability="tracker"):
        rows = [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []
        return [r for r in rows if r["argv"] == capability]

    def good(self):
        self.start([command()])
        self.work()
        self.accept("run", code=0)
        self.accepted()

    def test_the_life_of_a_task(self):
        self.connect()
        self.good()
        self.accept("finish", code=0)
        self.accept("finish", code=0)
        self.accept("finish", "--check", code=0)
        self.assertEqual([e["event"] for e in self.events()], ["task.started", "task.finished"])
        self.assertEqual(self.events()[1]["verdict"], "PASS")
        self.assertEqual([e["path"] for e in self.events("show")], [str(self.home / "REPORT.html")])

    def test_a_broken_or_slow_adapter_changes_nothing(self):
        for code in ("import sys; sys.exit('down')", "print('no json')", "raise SystemExit(3)"):
            with self.subTest(code):
                self.tearDown()
                self.setUp()
                self.connect(code)
                self.good()
                self.assertIn("adapter failed", self.accept("finish", code=0).stderr)

    def test_an_older_defect_gets_an_id_in_the_report_once(self):
        self.connect()
        self.put("old.sh", "exit 1\n")
        self.commit("old bug")
        self.start([command()])
        self.work()
        self.accept("run", code=0)
        self.search(scenario("N-1", run="sh old.sh", output="x"))
        self.search(kind="explore")
        self.accept("run", "--nearby")
        self.judge(nearby=[{"id": "N-1", "verdict": "confirmed", "evidence": "old.sh:1"}])
        self.accept("report", code=0)
        self.accept("report", code=0)
        found = [e for e in self.events() if e["event"] == "defect.found"]
        self.assertEqual([e["origin"] for e in found], ["pre-existing"])
        self.assertIn("T-", self.html().split("Recorded in the tracker")[1])

    def test_a_blocked_task_is_told_with_its_question(self):
        self.connect()
        self.start([command()])
        self.accept("report", "--blocked", "stuck", "--question", "Which one?", code=0)
        self.assertEqual(self.events()[-1]["question"], "Which one?")

    def test_personal_adapters_may_be_limited_to_projects(self):
        self.connect(projects=[str(self.root / "other")])
        self.good()
        self.assertEqual(self.events(), [])
        self.connect(projects=[str(self.proj)])
        self.accept("finish", code=0)
        self.assertEqual([e["event"] for e in self.events()], ["task.finished"])

    def test_a_project_adapter_runs_only_after_approval(self):
        cmd = self.connect(capabilities=())
        self.put(".claude/acceptance.config.json", json.dumps({"adapters": {"tracker": cmd}}))
        self.commit("settings")
        self.start([command()])
        self.assertEqual(self.events(), [])
        self.work()
        self.accept("run", code=4)
        self.accept("approve", code=0)
        self.accept("run", code=0)
        self.accepted()
        self.accept("finish", code=0)
        self.assertEqual([e["event"] for e in self.events()], ["task.finished"])

    def test_capture_through_an_adapter(self):
        self.connect("import json, shutil, sys\ne = json.load(sys.stdin)\nshutil.copy(e['workdir'] + '/screen.png', e['out'])\n", ("capture",))
        self.begin([shot()], capture=None)
        self.picture(NEW)
        self.commit("green")
        self.accept("run", code=3)
        self.accepted()
        shots = {f.read_bytes() for f in (self.home / "evidence").iterdir()}
        self.assertEqual(shots, {OLD, NEW})

    def test_secrets_do_not_leave(self):
        self.connect()
        token = "ghp_" + "a1B2" * 9
        self.start([command()])
        self.accept("report", "--blocked", "the key " + token + " is refused", "--question", token, code=0)
        self.assertNotIn(token, self.log.read_text())

    def test_the_list_and_the_ping(self):
        import subprocess
        from tests.test_accept import ACCEPT
        call = lambda *a: subprocess.run([sys.executable, str(ACCEPT), "adapters", "--project", str(self.proj)] + list(a), capture_output=True, text=True, env=self.env)
        self.assertEqual(call().stdout.count("not connected"), 3)
        self.connect()
        self.assertEqual(call("--test").stdout.count("answers"), 2)
        self.connect("import sys; sys.exit('down')")
        self.assertEqual(call("--test").returncode, 2)


if __name__ == "__main__":
    unittest.main()
