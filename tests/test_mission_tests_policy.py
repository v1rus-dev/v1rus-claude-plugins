"""When tests run in a mission: version 3 keeps them out of the steps, version 2 runs on as it was planned."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests.test_accept_mission import BUILD, CALL, FINAL, TestMissionAcceptance as AcceptanceCase, check
from tests.test_mission import HOOKS, MissionCase, milestone, step, vm

SUITE = "echo suite >> .git/ran; test ! -e red.txt"
SLOW = "echo slow >> .git/ran"
CLOSE = "sh::echo fix >> fix.txt; echo 'Exit: PASS' > $V1RUS_MISSION_DIR/finalize-M1.md; git add -A; git commit -qm review"


def new(sid, build="echo build >> .git/ran", **kw):
    s = dict(step(sid), build=build, tests="none: nothing critical", **kw)
    del s["check"]
    return s


def slice_(mid, **kw):
    x = milestone(mid, **kw)
    del x["check"]
    return x


def plan(**kw):
    return dict({"version": 3, "slug": "s", "goal": "g", "branch": "b", "suite": "pytest", "slow": "pytest -m slow slow/",
                 "milestones": [slice_("M1")], "steps": [new("S1", build="mypy src")]}, **kw)


class TestFormat(unittest.TestCase):
    def errors(self, **kw):
        return "\n".join(vm.validate(plan(**kw)))

    def test_a_step_cannot_run_tests(self):
        self.assertEqual(self.errors(), "")
        self.assertIn("S1: build runs tests", self.errors(steps=[new("S1", build="mypy src && pytest tests/test_cart.py")]))
        self.assertIn("S1: build runs tests", self.errors(suite="./ci.sh", steps=[new("S1", build="./ci.sh --quiet")]))
        self.assertIn("a step has no check", self.errors(steps=[dict(new("S1"), check="true")]))
        self.assertIn("preflight runs tests", self.errors(preflight="pytest"))

    def test_a_step_says_what_gets_a_test(self):
        s = new("S1")
        del s["tests"]
        self.assertIn("S1: missing tests", self.errors(steps=[s]))

    def test_the_suites_belong_to_the_mission(self):
        self.assertIn("a milestone has no check of its own", self.errors(milestones=[milestone("M1", check="pytest")]))
        self.assertIn("missing suite", self.errors(suite=""))
        self.assertIn("either slow", self.errors(slow=None))
        self.assertIn("either slow", self.errors(no_slow="none"))
        self.assertEqual(self.errors(slow=None, no_slow="the project has none"), "")
        self.assertIn("suite contains slow", self.errors(suite="pytest && ./e2e.sh", slow="./e2e.sh"))

    def test_a_planning_session_may_only_extend_a_suite(self):
        before = plan()
        changed = lambda **kw: "\n".join(vm.compare_plans(before, dict(before, **kw), "M1"))
        self.assertEqual(changed(suite="pytest && npm test"), "")
        self.assertIn("suite was changed", changed(suite="pytest tests/easy"))
        self.assertIn("suite was changed", changed(suite="pytest && npm test || true"))
        self.assertIn("slow was changed", changed(slow="true"))
        before = dict(plan(no_slow="none yet"), slow=None)
        self.assertEqual(changed(slow="pytest slow/", no_slow=None), "")
        self.assertIn("suite was changed", "\n".join(vm.compare_plans(plan(version=2), plan(version=2, suite="pytest && x"), "M1")))


class TestRuns(MissionCase):
    def planned(self, steps, **extra):
        return self.mission(steps, **dict({"version": 3, "suite": SUITE, "slow": SLOW, "milestones": [slice_("M1")]}, **extra))

    def ran(self):
        return (self.proj / ".git/ran").read_text().split()

    def test_builds_after_steps_the_suite_per_milestone_and_the_slow_tests_at_the_end(self):
        self.planned([new("S1"), new("S2", after=["S1"])], milestones=[slice_("M1"), slice_("M2")], budget={"close_min_lines": 10 ** 6})
        second = ("sh:done:python3 - <<'P'\nimport json,os\np=os.environ['V1RUS_MISSION_DIR']+'/mission.json'\nd=json.load(open(p))\n"
                              "d['steps'].append(dict(d['steps'][0], id='M2.S1', milestone='M2', status='todo'))\nd['steps'][-1].pop('attempts')\n"
                              "json.dump(d, open(p,'w'))\nP\ngit add -A; git commit -qm plan")
        r = self.run_mission(["done", "done", second, "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.ran(), "build build suite build suite suite slow".split())

    def close(self, action):
        self.planned([new("S1")], milestones=[slice_("M1"), slice_("M2")], budget={"close_min_lines": 1})
        return self.run_mission(["done", action, "blocked"])

    def test_after_a_review_only_the_affected_tests_run(self):
        affected = "echo affected >> .git/ran; sh ./cart-test.sh"
        (self.proj / "cart-test.sh").write_text("test -e fix.txt\n")
        mark = '\n"$V1RUS_MISSION_BIN" mark demo close:M1 done --tests "%s"' % affected
        self.close(CLOSE + mark)
        self.assertEqual(self.ran(), ["build", "suite", "affected"])
        self.assertIn("milestone M1 closed", self.log())

    def test_red_affected_tests_keep_the_milestone_open(self):
        (self.proj / "cart-test.sh").write_text("exit 1\n")
        self.close(CLOSE + '\n"$V1RUS_MISSION_BIN" mark demo close:M1 done --tests "sh ./cart-test.sh"')
        self.assertNotIn("milestone M1 closed", self.log())
        self.assertIn("red after the review fixes", self.task_file("failed.md"))

    def test_fixes_without_a_test_are_reported_and_built(self):
        self.close(CLOSE + '\n"$V1RUS_MISSION_BIN" mark demo close:M1 done --no-tests "a log text"')
        self.assertEqual(self.ran(), ["build", "suite", "build"])
        self.assertIn("Not proved yet: fixes of the review of M1", self.task_file("progress.md"))

    def test_a_review_that_changed_code_has_to_name_the_tests(self):
        refused = ('\n"$V1RUS_MISSION_BIN" mark demo close:M1 done 2>> .git/said || true'
                   '\n"$V1RUS_MISSION_BIN" mark demo close:M1 done --tests "%s" 2>> .git/said || true'
                   '\n"$V1RUS_MISSION_BIN" mark demo close:M1 done --tests true 2>> .git/said || true' % SUITE)
        self.close(CLOSE + refused)
        said = (self.proj / ".git/said").read_text()
        self.assertIn("the review changed the product", said)
        self.assertIn("the whole suite is not run again", said)
        self.assertIn("does not look like a test run", said)
        self.assertNotIn("milestone M1 closed", self.log())

    def test_a_review_without_fixes_runs_nothing(self):
        self.close("close_receipt_only")
        self.assertEqual(self.ran(), ["build", "suite"])
        self.assertIn("milestone M1 closed", self.log())

    def test_a_red_suite_at_the_end_is_not_done(self):
        self.planned([new("S1")], slow="echo slow >> .git/ran; test -e fixed.txt")
        fix = "sh:done:echo x > fixed.txt; git add -A; git commit -qm fix"
        r = self.run_mission(["done", "done", fix])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("the slow suite at the end of the mission is red", self.task_file("failed.md"))
        self.assertEqual(self.ran(), "build suite suite slow suite slow".split())

    def test_no_slow_tests_is_said(self):
        self.planned([new("S1")], slow=None, no_slow="they need a device")
        self.run_mission(["done", "done"])
        self.assertIn("Not verified: no slow tests ran at the end of the mission — they need a device", self.task_file("progress.md"))

    def test_a_wrapper_that_runs_tests_is_corrected_once(self):
        hidden = "echo '5 tests run: 5 passed'"
        self.planned([new("S1", build=hidden), new("S2", build=hidden, after=["S1"]), new("S3", build=hidden, after=["S2"])])
        r = self.run_mission(["done", "noop_plan", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "replan:M1", "S2", "S3", "final"])
        self.assertIn("ran tests, by its output", self.task_file("failed.md"))

    def test_a_mission_of_the_old_format_runs_as_it_was_planned(self):
        """The plugin updates under a mission: tests in step checks, a copied milestone check, every one again at the end."""
        for state in ("planned", "running"):
            with self.subTest(state):
                (self.proj / ".git/ran").unlink(missing_ok=True)
                self.argv_log.write_text("")
                self.mission([step("S1", check="echo pytest-S1 >> .git/ran"), step("S2", ["S1"], check="echo pytest-S2 >> .git/ran")],
                             milestones=[milestone("M1", check="echo full >> .git/ran")], suite="ignored")
                if state == "running":            # an older runner started it: its state has none of the new keys
                    st = self.state()
                    st = {k: v for k, v in st.items() if k in ("sessions", "strict_checks", "dirty_start", "cost_usd")}
                    (self.proj / ".claude/tasks/demo/runtime/runner.json").write_text(json.dumps(dict(st, status="stopped")))
                r = self.run_mission(["done", "done", "done"])
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(self.ran(), ["pytest-S1", "pytest-S2", "full", "full"])

    def test_validate_points_a_new_plan_to_the_new_format(self):
        self.mission([step("S1", check="pytest")], milestones=[milestone("M1")])
        r = subprocess.run([sys.executable, str(vm.__file__), "validate", "demo", "--project", str(self.proj)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("version 2 is the old format", r.stdout)

    def hook(self, command, version=3, session="S1"):
        d = self.mission([new("S1")], version=version, suite="cargo nextest run --workspace", slow="cargo nextest run --run-ignored all -p e2e")
        env = dict(os.environ, V1RUS_MISSION="demo", V1RUS_MISSION_DIR=str(d), V1RUS_MISSION_STEP=session, V1RUS_MISSION_SESSION="1")
        return subprocess.run([sys.executable, str(HOOKS)], input=json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                              "tool_input": {"command": command}}), env=env, capture_output=True, text=True)

    def test_a_session_cannot_run_the_whole_suite(self):
        r = self.hook("cargo nextest run --workspace 2>&1 | tail")
        self.assertEqual(r.returncode, 2)
        self.assertIn("The runner runs it itself", r.stderr)
        (self.proj / "x").write_text("x")
        self.assertEqual(self.hook("cargo nextest run -p cart").returncode, 0)

    def test_an_old_mission_session_can(self):
        self.assertEqual(self.hook("cargo nextest run --workspace", version=2).returncode, 0)


class TestContract(AcceptanceCase):
    """A criterion about the whole suite shares the runner's run instead of adding one."""

    RUN = "echo x >> \"$COUNT\"; sh app.sh"

    def setUp(self):
        super().setUp()
        self.count = Path(self.tmp.name) / "count"
        os.environ["COUNT"] = str(self.count)

    def tearDown(self):
        os.environ.pop("COUNT")
        super().tearDown()

    def test_the_suite_runs_once_per_milestone_and_once_at_the_end(self):
        whole = check(run=self.RUN)
        self.planned(whole, dict(whole, proves="nothing else broke"), steps=[new("M1.S1")], milestones=[slice_("M1")], version=3, suite=self.RUN,
                     no_slow="the project has none")
        judge = FINAL.replace("run demo --confirm", "run demo")
        r = self.run_mission([BUILD, "sh:done:echo '# note' >> app.sh; git add app.sh; git commit -qm fix; " + judge[len("sh:done:"):]])
        self.assertEqual(self.status(), "done", r.stdout + r.stderr + self.log())
        self.assertEqual(self.count.read_text().split(), ["x", "x"])          # the end of M1; the finished mission
        self.assertIn("green in the acceptance run of this code; not repeated", self.log())

    def test_another_form_of_the_suite_is_refused_and_slow_waits_for_the_end(self):
        d = self.planned(check(milestone="M1"), check(run="sh slow.sh", milestone="M1"), steps=[new("M1.S1")], milestones=[slice_("M1")], version=3,
                         suite="pytest", slow="sh slow.sh")
        self.assertIn("later        AC-2.1", self.accept("run", "--milestone", "M1", code=2))
        c = json.loads((d / "acceptance.json").read_text())
        c["criteria"][0]["checks"][0]["run"] = "pytest -q | cat"
        (d / "acceptance.json").write_text(json.dumps(c))
        r = subprocess.run("%s validate demo --project %s" % (CALL, self.proj), shell=True, capture_output=True, text=True)
        self.assertIn("runs the whole suite of the mission again", r.stderr)
        m = json.loads((d / "mission.json").read_text())             # slow differs from the suite by an option only
        (d / "mission.json").write_text(json.dumps(dict(m, slow="pytest --runslow")))
        c["criteria"][0]["checks"][0]["run"] = "pytest --runslow"
        (d / "acceptance.json").write_text(json.dumps(c))
        r = subprocess.run("%s validate demo --project %s" % (CALL, self.proj), shell=True, capture_output=True, text=True)
        self.assertNotIn("of the mission again", r.stderr)


for name in [n for n in dir(AcceptanceCase) if n.startswith("test_")]:
    setattr(TestContract, name, None)             # only the set-up is inherited
del AcceptanceCase


if __name__ == "__main__":
    unittest.main()
