"""What an independent attack on the mission runner found: work lost or a mission called finished when it was not."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_mission import MissionCase, milestone, step, vm  # noqa: E402

WORK = "echo w >> w.txt; git add w.txt; git commit -qm w"


class TestMissionHoles(MissionCase):
    def test_work_left_on_another_branch_is_not_done(self):
        self.mission([step("S1")])
        r = self.run_mission(["sh:done:git checkout -qb side; " + WORK, "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("left the branch feature/demo", self.task_file("failed.md"))
        self.assertEqual(self.git("branch", "--show-current"), "feature/demo")
        self.assertIn("w.txt", self.git("show", "--name-only", "--format=", "refs/v1rus-mission/demo/stray-1"))
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "S1", "final"])

    def test_a_detached_head_is_not_done(self):
        self.mission([step("S1")])
        self.run_mission(["sh:done:git checkout -q --detach; " + WORK, "done", "done"])
        self.assertIn("left the branch", self.log())
        self.assertEqual(self.remote_head(), self.git("rev-parse", "feature/demo"))

    def test_a_side_branch_merged_back_is_fine(self):
        self.mission([step("S1")])
        self.run_mission(["sh:done:git checkout -qb side; " + WORK + "; git checkout -q feature/demo; git merge -q side", "done"])
        self.assertNotIn("left the branch", self.log())
        self.assertEqual(self.state()["status"], "done")

    def test_rewritten_history_stops_the_mission(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        self.run_mission(["done", "sh:done:git reset -q --hard HEAD~1; " + WORK])
        self.assertEqual(self.state()["status"], "blocked")
        self.assertIn("rewrote the history", self.task_file("blocker.md"))

    def test_an_empty_commit_is_no_progress(self):
        self.mission([step("S1")])
        self.run_mission(["sh:done:git commit -q --allow-empty -m nothing"] * 3)
        self.assertEqual(self.state()["status"], "blocked")
        self.assertIn("without a new commit", self.task_file("failed.md"))

    def test_a_session_that_cleans_the_tree_does_not_stop_the_runner(self):
        self.mission([step("S1")])
        r = self.run_mission(["sh::git clean -qfdx", "done", "done"])
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(self.state()["status"], "done")

    def test_a_rejected_plan_resets_nothing_it_could_not_put_aside(self):
        self.mission([step("S1")], milestones=[milestone("M1"), milestone("M2", after=["M1"])])
        lock = "echo mine > mine.txt; touch .git/index.lock"
        self.run_mission(["done", "sh:blocked:%s" % lock])
        self.assertEqual((self.proj / "mine.txt").read_text(), "mine\n")
        os.remove(self.proj / ".git/index.lock")
        self.assertEqual(self.state()["status"], "blocked")
        self.assertIn("nothing was reset", self.log())

    def test_a_plan_changed_before_a_limit_is_put_back(self):
        d = self.mission([step("S1")])
        limit = 'echo \'{"session_id":"s","is_error":true,"result":"resets 3:45pm, you have hit your session limit"}\'; '
        tamper = "sed -i 's/\"goal\": \"demo\"/\"goal\": \"easy\"/' .claude/tasks/demo/mission.json; "
        self.assertIn('"goal": "demo"', (d / "mission.json").read_text())
        self.run_mission(["sh::" + tamper + limit
                          + 'mkdir -p $V1RUS_MISSION_DIR/runtime/failures; echo \'{"error":"rate_limit","details":"x"}\' > $V1RUS_MISSION_DIR/runtime/failures/1.json',
                          "done", "done"])
        self.assertEqual(self.data()["goal"], "demo")
        self.assertIn("session 1 changed mission.json; restored", self.log())

    def test_words_of_a_limit_alone_do_not_loop(self):
        self.mission([step("S1")])
        self.fake.write_text("import sys\nprint('Error: rate limit exceeded in the tested service')\nsys.exit(1)\n")
        self.run_mission([])
        self.assertEqual(self.state()["status"], "blocked")

    def test_one_mission_per_working_tree(self):
        import fcntl
        self.mission([step("S1")])
        with open(self.proj / ".git/v1rus-mission.lock", "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            r = self.run_mission(["done"])
        self.assertEqual(r.returncode, 4)
        self.assertIn("another mission runs in this working tree", r.stderr)
        self.assertEqual(self.calls(), [])

    def test_an_ignored_task_folder_is_named_at_the_start(self):
        self.mission([step("S1")])
        self.git("rm", "-rq", "--cached", ".claude")
        (self.proj / ".gitignore").write_text(".claude/\n")
        self.git("add", ".gitignore")
        self.git("commit", "-qm", "ignore")
        r = self.run_mission(["done"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("git ignores .claude/tasks/demo/mission.json", r.stdout)

    def test_a_contract_that_disappeared_stops_the_start(self):
        self.mission([step("S1")])
        self.run_mission(["blocked"])
        p = self.proj / ".claude/tasks/demo/runtime/runner.json"
        p.write_text(p.read_text().replace('"contract": false', '"contract": true'))
        r = self.run_mission(["done"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("acceptance.json was there before and is gone", r.stdout)

    def test_a_folder_named_like_the_branch(self):
        self.mission([step("S1")])
        (self.proj / "feature/demo").mkdir(parents=True)
        (self.proj / "feature/demo/x").write_text("x\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "folder")
        self.git("branch", "-f", "main")
        self.git("checkout", "-q", "main")
        self.run_mission(["done", "done"])
        self.assertEqual(self.state()["status"], "done")

    def test_wrong_types_are_errors_and_not_tracebacks(self):
        data = {"version": 2, "slug": "demo", "branch": "b", "goal": "g", "milestones": [milestone("M1")], "steps": [step("S1")]}
        for bad in ({"budget": {"cost_usd": "5"}}, {"budget": []}, {"final": None}):
            self.assertTrue(vm.validate(dict(data, **bad)), bad)

    def test_a_reset_just_passed_is_not_tomorrow(self):
        import datetime as dt
        now = dt.datetime(2026, 1, 5, 15, 0, 30).timestamp()
        self.assertEqual(vm.parse_reset("resets 3pm", now), now)
        self.assertGreater(vm.parse_reset("resets 2pm", now), now + 3600 * 20)


if __name__ == "__main__":
    unittest.main()
