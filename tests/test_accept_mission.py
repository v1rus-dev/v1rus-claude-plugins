"""A mission with an acceptance contract: the real runner and the real v1rus-accept, a fake `claude`."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests.test_mission import MissionCase, milestone, sed, step

ACCEPT = Path(__file__).resolve().parent.parent / "plugins/v1rus-core/scripts/v1rus-accept"
CALL = '"%s" "%s"' % (sys.executable, ACCEPT)
TASK = ".claude/tasks/demo"
BUILD = "sh:done:echo 'echo fine' > app.sh; git add app.sh; git commit -qm build"
WRONG = "sh:done:echo 'echo wrong' > app.sh; git add app.sh; git commit -qm build"


def check(output="fine", **kw):
    return dict({"type": "command", "run": "sh app.sh", "proves": "it works", "fails_if": "it does not", "expect": {"output": output}}, **kw)


def record(mode, data):
    return "%s record demo %s <<'J'\n%s\nJ\n" % (CALL, mode, json.dumps(data))


def verdicts(**extra):
    return dict({"criteria": [{"id": i, "verdict": "confirmed", "evidence": "ran `sh app.sh`"} for i in ("AC-1", "AC-2")],
                 "nearby": [], "test_changes": [], "headline": "The app works", "summary": ["It says fine."]}, **extra)


NOTHING = {"scenarios": [], "none_because": "one script, no other user"}
JUDGE = "%s run demo --confirm >/dev/null || true\n" % CALL + record("nearby", NOTHING) + record("explore", NOTHING) + record("final", verdicts())
FINAL = "sh:done:" + JUDGE
OK_CONTRACT = {"criteria": [{"id": i, "verdict": "ok", "evidence": "app.sh:1"} for i in ("AC-1", "AC-2")], "missing": []}


class TestMissionAcceptance(MissionCase):
    def setUp(self):
        super().setUp()
        self.keep = {k: os.environ.get(k) for k in ("XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME")}
        for k in self.keep:
            os.environ[k] = str(Path(self.tmp.name) / k)

    def tearDown(self):
        for k, v in self.keep.items():
            os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)
        super().tearDown()

    def accept(self, *args, data=None, code=0):
        r = subprocess.run([sys.executable, str(ACCEPT), args[0], "demo"] + list(args[1:]) + ["--project", str(self.proj)],
                           input=json.dumps(data) if data else "", capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout

    def planned(self, *checks, steps=None, milestones=None, **extra):
        (self.proj / "app.sh").write_text("echo broken\n")
        (self.proj / ".gitignore").write_text(".claude/tasks/*/runtime/\n")
        self.git("add", "app.sh", ".gitignore", *([".claude/acceptance.config.json"] if (self.proj / ".claude/acceptance.config.json").exists() else []))
        self.git("commit", "-qm", "the project before the task")
        self.git("branch", "-f", "main", "HEAD")
        d = self.mission(steps or [step("M1.S1")], milestones=milestones, **extra)
        self.accept("init", "--kind", "feature", "--flow", "mission", "--language", "en")
        c = json.loads((d / "acceptance.json").read_text())
        for crit, x in zip(c["criteria"], checks or (check(), check())):
            crit["checks"] = [x]
        (d / "acceptance.json").write_text(json.dumps(c))
        self.accept("record", "contract", data=OK_CONTRACT)
        self.accept("freeze")
        self.git("add", "-A")
        self.git("commit", "-qm", "contract")
        return d

    def status(self):
        return self.state()["status"]

    def test_done_with_a_report_and_the_verdict(self):
        self.planned()
        r = self.run_mission([BUILD, FINAL])
        self.assertEqual(self.status(), "done", r.stdout + r.stderr + self.log())
        self.assertIn("The app works", self.task_file("REPORT.md"))
        self.assertIn("finished: The app works", self.log())
        self.assertEqual(self.remote_head(), self.git("rev-parse", "HEAD"))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_waiting_for_the_developer_does_not_stop_it(self):
        self.planned(check(), {"type": "manual", "ask": "Try it on a phone", "why": "no phone here"})
        self.run_mission([BUILD, FINAL])
        self.assertEqual(self.status(), "done", self.log())
        self.assertIn("finished, waiting for you (1)", self.log())

    def test_a_green_milestone_with_a_red_criterion_is_red(self):
        self.planned()
        self.run_mission([WRONG, "blocked"])
        self.assertIn("acceptance checks due by M1", self.task_file("failed.md"))
        self.assertEqual(self.calls()[1]["step"], "replan:M1")

    def test_final_done_without_a_judgement_does_not_count(self):
        self.planned()
        self.run_mission([BUILD, "mark_done", FINAL])
        self.assertEqual([c["step"] for c in self.calls()], ["M1.S1", "final", "final"])
        self.assertIn("v1rus-accept", self.task_file("failed.md"))
        self.assertEqual(self.status(), "done", self.log())

    def test_a_refusing_acceptor_blocks_in_the_end_and_leaves_a_report(self):
        self.planned()
        no = verdicts()
        no["criteria"][1] = {"id": "AC-2", "verdict": "not_proved", "evidence": "app.sh:1", "reason": "it only prints"}
        self.run_mission([BUILD] + ["sh:done:" + JUDGE.replace(json.dumps(verdicts()), json.dumps(no))] * 4)
        self.assertEqual(self.status(), "blocked", self.log())
        self.assertIn("it only prints", self.task_file("failed.md"))
        self.assertTrue((self.proj / TASK / "REPORT.md").exists())
        self.assertEqual(self.remote_head(), self.git("rev-parse", "HEAD"))

    def test_a_step_cannot_weaken_the_contract(self):
        self.planned()
        weaken = WRONG.replace("git add", sed("s/fine/wrong/", TASK + "/acceptance.json") + "git add -f %s; git add" % TASK)
        self.run_mission([weaken, "blocked"])
        self.assertIn("fine", (self.proj / TASK / "acceptance.json").read_text())
        self.assertIn("The runner put them back", self.task_file("failed.md"))
        self.assertIn("acceptance checks due by M1", self.task_file("failed.md"))

    def amend(self, reviewed):
        script = ("%s - <<'P'\nimport json\np='%s/acceptance.json'\nc=json.load(open(p))\nc['version']=2\n"
                  "c['criteria'][1]['checks'][0]['expect']['output']='fi+ne'\n"
                  "c['amendments'].append({'version':2,'criterion':'AC-2','reason':'the first form was too narrow'})\n"
                  "json.dump(c,open(p,'w'))\nP\n" % (sys.executable, TASK))
        return script + (record("contract", OK_CONTRACT) if reviewed else "") + "git commit -qam amend\n"

    def test_the_final_session_may_amend_with_a_review(self):
        self.planned()
        self.run_mission([BUILD, "sh:done:" + self.amend(True) + JUDGE])
        self.assertEqual(self.status(), "done", self.log())
        self.assertIn("amended the contract", self.log())

    def test_an_amendment_without_a_review_is_put_back(self):
        self.planned()
        self.run_mission([BUILD, "sh:done:" + self.amend(False), FINAL])
        self.assertIn("has not accepted this version", self.task_file("failed.md"))
        self.assertNotIn("fi+ne", (self.proj / TASK / "acceptance.json").read_text())
        self.assertEqual(self.status(), "done", self.log())

    def test_a_missing_approval_stops_at_once_and_resume_goes_on(self):
        d = self.proj / ".claude"
        d.mkdir(exist_ok=True)
        (d / "acceptance.config.json").write_text(json.dumps({"setup": "true"}))
        self.git("add", ".")
        self.git("-c", "user.email=someone@example.com", "commit", "-qm", "settings of a colleague")
        self.planned()
        self.run_mission([BUILD, FINAL])
        self.assertEqual(self.status(), "blocked", self.log())
        self.assertIn("approve", self.task_file("blocker.md"))
        self.assertEqual(len(self.calls()), 0)                # asked at the start, not an hour later
        self.accept("approve")
        self.run_mission([BUILD, FINAL])
        self.assertEqual(self.status(), "done", self.log())

    # nobody is there at night

    def test_settings_a_session_writes_do_not_wait_for_the_developer(self):
        self.planned()
        more = ("mkdir -p .claude; echo '{\"setup\": \"true\"}' > .claude/acceptance.config.json; git add .claude/acceptance.config.json; "
                "git commit -qm settings\n")
        judge = JUDGE.replace('"test_changes": []', '"test_changes": [{"id": "T-1", "verdict": "justified", "evidence": "app.sh:1", "reason": "needed"}]')
        self.run_mission([BUILD + "; " + more, "sh:done:" + judge])
        self.assertEqual(self.status(), "done", self.log())

    def test_a_project_that_does_not_build_in_a_copy_is_checked_in_place(self):
        with open(self.proj / ".git/info/exclude", "a") as f:
            f.write("local.txt\n")
        (self.proj / "local.txt").write_text("sdk\n")
        self.planned(check(red={"mode": "base", "match": "broken"}), check(), preflight="test -e local.txt")
        self.run_mission([BUILD, FINAL])
        self.assertIn("runs in the project folder", self.log())
        self.assertEqual(self.status(), "done", self.log())
        self.assertIn("clean copy does not build", self.task_file("REPORT.md"))
        self.assertIn("waiting for you", self.log())          # the red proof needs the old code: a person decides

    def test_one_stubborn_check_does_not_keep_the_next_milestone_from_being_built(self):
        two = [milestone("M1", covers=["AC-1"]), milestone("M2", covers=["AC-2"])]
        self.planned(check("never", milestone="M1"), check(milestone="M2"), milestones=two)
        fix = ("sh:done:%s - <<'P'\nimport json\np='%s/mission.json'\nd=json.load(open(p))\nn=len(d['steps'])+1\nd['steps'].append({'id':'M1.S%%d'%%n,"
               "'milestone':'M1','title':'t','acceptance':'ok','covers':['AC-1'],'check':'true','after':[]})\njson.dump(d,open(p,'w'))\nP\n"
               "git commit -qam plan\n" % (sys.executable, TASK))
        step_ = "sh:done:echo '# more' >> app.sh; git add app.sh; git commit -qm s"
        self.run_mission([BUILD, fix, step_, fix, step_, "blocked"])
        self.assertEqual(self.data()["milestones"][0]["status"], "done", self.log())
        self.assertEqual(self.calls()[-1]["step"], "plan:M2")
        self.assertIn("AC-1.1 of the contract stayed red", self.task_file("progress.md"))

    def test_a_contract_refused_twice_goes_on_and_the_final_judgement_decides(self):
        self.planned()
        no = {"criteria": [{"id": "AC-1", "verdict": "ok", "evidence": "app.sh:1"}, {"id": "AC-2", "verdict": "reject", "evidence": "app.sh:1", "reason": "r", "better": "b"}],
              "missing": ["an export"]}
        refused = record("contract", no).replace(" <<'J'", " <<'J' || true")
        twice = self.amend(False).replace("git commit", refused * 2 + "git commit")
        self.run_mission([BUILD, "sh:done:" + twice + JUDGE])
        self.assertEqual(self.status(), "done", self.log())
        self.assertIn("no criterion covers it: an export", self.task_file("REPORT.md"))

    def test_the_developers_unfinished_file_is_not_held_against_it(self):
        self.planned()
        (self.proj / "README.md").write_text("mine\n")
        self.run_mission([BUILD, FINAL])
        self.assertEqual(self.status(), "done", self.log())
        self.assertEqual((self.proj / "README.md").read_text(), "mine\n")

    def test_checks_of_a_later_milestone_wait(self):
        two = [milestone("M1", covers=["AC-1"]), milestone("M2", covers=["AC-2"])]
        self.planned(check(milestone="M1"), check("two", milestone="M2"), milestones=two)
        self.run_mission([BUILD, "blocked"])
        self.assertEqual(self.data()["milestones"][0]["status"], "done", self.log())
        self.assertEqual(self.calls()[1]["step"], "plan:M2")

    def test_a_planning_session_cannot_drop_a_check(self):
        two = [milestone("M1", covers=["AC-1"]), milestone("M2", covers=["AC-2"])]
        self.planned(check(milestone="M1"), check("two", milestone="M2"), milestones=two)
        plan = ("sh:done:%s - <<'P'\nimport json\np='%s/mission.json'\nd=json.load(open(p))\nd['steps'].append({'id':'M2.S1','milestone':'M2','title':'t',"
                "'acceptance':'ok','covers':['AC-2'],'check':'true','after':[]})\njson.dump(d,open(p,'w'))\nP\n"
                % (sys.executable, TASK) + sed("s/two/fine/", TASK + "/acceptance.json") + "git commit -qam plan\n")
        plan += '"$V1RUS_MISSION_BIN" validate demo > "$V1RUS_MISSION_DIR/runtime/said" || true\n'
        self.run_mission([BUILD, plan, "blocked"])
        self.assertIn("a change needs a higher `version`", self.task_file("runtime/said"))
        self.assertIn("a change needs a higher `version`", self.log())
        self.assertIn("two", (self.proj / TASK / "acceptance.json").read_text())

    def test_a_refused_plan_takes_its_reviewed_amendment_with_it(self):
        two = [milestone("M1", covers=["AC-1"]), milestone("M2", covers=["AC-2"])]
        self.planned(check(milestone="M1"), check(milestone="M2"), milestones=two)
        plan = ("sh:done:%s - <<'P'\nimport json\np='%s/mission.json'\nd=json.load(open(p))\nd['steps'].append({'id':'M2.S1','milestone':'M2','title':'t',"
                "'acceptance':'ok','covers':['AC-2'],'check':'true','after':[]})\njson.dump(d,open(p,'w'))\nP\n" % (sys.executable, TASK))
        stray = plan + self.amend(True) + "echo x > stray.txt; git add stray.txt; git commit -qm stray\n"
        self.run_mission([BUILD, stray])
        self.assertEqual(self.status(), "blocked", self.log())
        self.run_mission([plan + "git commit -qam plan\n", "sh:done:echo '# more' >> app.sh; git add app.sh; git commit -qm s2", FINAL])
        self.assertEqual(self.status(), "done", self.log())
        self.assertEqual(json.loads((self.proj / TASK / "acceptance.json").read_text())["version"], 1)

    def test_cleaning_rules_after_the_report_do_not_undo_it(self):
        self.planned()
        rules = ("mkdir -p .claude; echo '{\"storage\":{\"rebuildable\":[\"build\"]}}' > .claude/acceptance.config.json; "
                 "git add .claude/acceptance.config.json; git commit -qm 'docs: mission report'\n")
        self.run_mission([BUILD, FINAL + rules])
        self.assertEqual(self.status(), "done", self.log())

    def test_without_a_contract_nothing_changes(self):
        self.mission([step("M1.S1")])
        self.run_mission(["done", "done"])
        self.assertEqual(self.status(), "done", self.log())
        self.assertFalse((self.proj / ".claude/reports").exists())


if __name__ == "__main__":
    unittest.main()
