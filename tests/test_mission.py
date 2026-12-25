"""Tests for plugins/v1rus-core/bin/v1rus-mission and hooks/mission-hooks.py, with a fake `claude`."""

import importlib.machinery
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["V1RUS_GATE_DIR"] = ""             # never the real queue of this computer
ROOT = Path(__file__).resolve().parent.parent
RUNNER = ROOT / "plugins" / "v1rus-core" / "scripts" / "v1rus-mission"
HOOKS = ROOT / "plugins" / "v1rus-core" / "hooks" / "mission-hooks.py"


def load_runner():
    loader = importlib.machinery.SourceFileLoader("v1rus_mission", str(RUNNER))
    spec = importlib.util.spec_from_loader("v1rus_mission", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


vm = load_runner()

FAKE_CLAUDE = textwrap.dedent('''\
    #!/usr/bin/env python3
    """Fake claude -p: pops the next action from $FAKE_SCENARIO and acts it out."""
    import json, os, subprocess, sys
    scen = os.environ["FAKE_SCENARIO"]
    with open(scen) as f:
        actions = json.load(f)
    action = actions.pop(0) if actions else "silent"
    with open(scen, "w") as f:
        json.dump(actions, f)
    with open(os.environ["FAKE_ARGV_LOG"], "a") as f:
        f.write(json.dumps({"argv": sys.argv[1:], "step": os.environ.get("V1RUS_MISSION_STEP"),
                            "action": action, "tool_home": os.environ.get("FAKE_TOOL_HOME")}) + "\\n")
    slug, step, n = os.environ["V1RUS_MISSION"], os.environ["V1RUS_MISSION_STEP"], os.environ["V1RUS_MISSION_SESSION"]
    mark = [sys.executable, os.environ["V1RUS_MISSION_BIN"], "mark", slug, step]
    def commit(receipt="Exit: PASS"):
        if step.startswith("close:") and receipt:
            with open(os.path.join(os.environ["V1RUS_MISSION_DIR"], "finalize-%s.md" % step[6:]), "w") as f:
                f.write("# Review\\n\\n%s\\n" % receipt)
        with open("work-%s.txt" % step, "a") as f:
            f.write("session %s\\n" % n)
        subprocess.run(["git", "add", "-A"], check=True)
        subprocess.run(["git", "commit", "-q", "-m", "[%s] %s" % (slug, step)], check=True)
    def ok():
        print(json.dumps({"session_id": "sess-" + n, "is_error": False, "subtype": "success", "result": "ok",
                          "total_cost_usd": 1.5}))
        sys.exit(0)
    if action.startswith("sh:"):               # a session of the test's own making, then this outcome
        outcome, script = action[3:].split(":", 1)
        subprocess.run(["bash", "-ec", script], check=True)
        if outcome:
            subprocess.run(mark + outcome.split(","), check=True)
        ok()
    if action == "done":
        commit(); subprocess.run(mark + ["done"], check=True); ok()
    if action == "done_and_stop":
        commit(); subprocess.run(mark + ["done"], check=True)
        open(os.path.join(os.environ["V1RUS_MISSION_DIR"], "runtime", "stop.request"), "w").close(); ok()
    mdir = os.environ["V1RUS_MISSION_DIR"]
    mf = os.path.join(mdir, "mission.json")
    def plan_commit(d, code=False):
        with open(mf, "w") as f:
            json.dump(d, f)
        if code:
            with open("code.txt", "w") as f:
                f.write("planning sessions do not write code\\n")
            subprocess.run(["git", "add", "code.txt"], check=True)
        subprocess.run(["git", "add", mdir], check=True)
        subprocess.run(["git", "commit", "-q", "-m", "plan"], check=True)
        subprocess.run(mark + ["done"], check=True); ok()
    if action == "replan":
        subprocess.run(mark + ["replan", "--note", "S1 needs a schema step first"], check=True); ok()
    if action == "tamper":                     # a step session rewrites the plan through the shell
        commit()
        with open(mf) as f:
            d = json.load(f)
        d["goal"] = "tampered"
        with open(mf, "w") as f:
            json.dump(d, f)
        subprocess.run(["git", "commit", "-qam", "tamper"], check=True)
        subprocess.run(mark + ["done"], check=True); ok()
    if action == "done_staged":                # commits, then leaves another file staged
        commit()
        with open("staged.txt", "w") as f:
            f.write("not the step's\\n")
        subprocess.run(["git", "add", "staged.txt"], check=True)
        subprocess.run(mark + ["done"], check=True); ok()
    if action == "close_stale":                # fixes something, reviews nothing
        with open("work-fix.txt", "a") as f:
            f.write("fix\\n")
        subprocess.run(["git", "add", "work-fix.txt"], check=True)
        subprocess.run(["git", "commit", "-q", "-m", "fix"], check=True)
        subprocess.run(mark + ["done"], check=True); ok()
    if action == "close_receipt_only":
        with open(os.path.join(mdir, "finalize-M1.md"), "w") as f:
            f.write("Exit: PASS\\n")
        subprocess.run(["git", "add", mdir], check=True)
        subprocess.run(["git", "commit", "-q", "-m", "review"], check=True)
        subprocess.run(mark + ["done"], check=True); ok()
    if action.startswith("close_"):            # a review without a receipt, or with this Exit line
        commit(action[6:] if action != "close_none" else None)
        subprocess.run(mark + ["done"], check=True); ok()
    if action in ("tidy", "blocked_wip"):
        if action == "tidy":                   # removes what the last session left, commits nothing
            subprocess.run(["git", "rm", "-qf", "--cached", "staged.txt"], check=True)
            os.remove("staged.txt")
            subprocess.run(mark + ["done"], check=True); ok()
        with open("wip.txt", "w") as f:
            f.write("half\\n")
        subprocess.run(mark + ["blocked", "--note", "needs a decision"], check=True); ok()
    if action == "retry_note":
        commit()
        subprocess.run(mark + ["retry", "--note", "%s of 7 screens done" % n], check=True); ok()
    if action == "done_secret":                # a note that carries a token
        with open(os.path.join(os.environ["V1RUS_MISSION_DIR"], "progress.md"), "a") as f:
            f.write("used ghp_" + "a1B2" * 9 + "\\n")
        commit(); subprocess.run(mark + ["done"], check=True); ok()
    if action == "done_edits_mine":            # changes the developer's unfinished file and leaves it so
        commit()
        with open("mine.txt", "a") as f:
            f.write("more\\n")
        subprocess.run(mark + ["done"], check=True); ok()
    if action == "done_pushed":                # commits and pushes its commit before marking
        commit()
        subprocess.run(["git", "push", "-q", "origin", "HEAD"], check=True)
        subprocess.run(mark + ["done"], check=True); ok()
    if action == "mark_done":
        subprocess.run(mark + ["done"], check=True); ok()
    if action == "break_json":
        with open(mf, "w") as f:
            f.write("{ half-written")
        ok()
    if action in ("plan_then_limit", "plan_blocked", "replan_final"):
        with open(mf) as f:
            d = json.load(f)
        if action == "plan_then_limit":
            mid = step.split(":", 1)[1]
            d["steps"].append({"id": "%s.S1" % mid, "milestone": mid, "title": "planned", "acceptance": "ok",
                               "covers": ["AC-2"], "check": "true", "after": []})
        elif action == "plan_blocked":
            d["goal"] = "changed before giving up"
        else:
            d["final"] = {"status": "done"}
        with open(mf, "w") as f:
            json.dump(d, f)
        subprocess.run(["git", "add", "-A"], check=True)
        subprocess.run(["git", "commit", "-q", "-m", "plan"], check=True)
        if action == "plan_then_limit":
            print(json.dumps({"session_id": "sess-" + n, "is_error": True, "result": "You've hit your session limit · resets 3:45pm"}))
            sys.exit(1)
        if action == "plan_blocked":
            subprocess.run(mark + ["blocked", "--note", "the requirements contradict each other"], check=True); ok()
        subprocess.run(mark + ["done"], check=True); ok()
    if action in ("replan_ok", "replan_bad", "replan_code", "replan_drop", "plan", "plan_big", "triage", "fix"):
        with open(mf) as f:
            d = json.load(f)
        mid = step.split(":", 1)[1]
        if action == "replan_ok":                  # insert a prerequisite before the first todo step
            i = next(i for i, s in enumerate(d["steps"]) if s["milestone"] == mid and s.get("status", "todo") == "todo")
            target = d["steps"][i]["id"]
            pid = "%sp%d" % (target, len(d["steps"]))
            pre = dict(d["steps"][i], id=pid, title="prerequisite", after=list(d["steps"][i].get("after", [])))
            d["steps"][i]["after"] = [pid]
            d["steps"].insert(i, pre)
        elif action == "replan_drop":              # AC-2 quietly disappears from the plan
            for s in d["steps"]:
                s["covers"] = ["AC-1"]
        elif action == "replan_bad":
            d["goal"] = "something else"
        elif action in ("plan", "plan_big"):
            for k in range(1, (6 if action == "plan_big" else 3)):
                d["steps"].append({"id": "%s.S%d" % (mid, k), "milestone": mid, "title": "planned %d" % k,
                                   "acceptance": "ok", "covers": ["AC-2"], "check": "true", "after": []})
        elif action == "triage":                   # first open entry -> a step, the rest -> follow-ups
            opened = [x for x in d.get("found", []) if x["status"] == "open"]
            for j, e in enumerate(opened):
                e["status"] = "planned" if j == 0 else "followup"
            d["steps"].append({"id": "%s.F1" % mid, "milestone": mid, "title": "found work", "acceptance": "ok",
                               "covers": ["AC-1"], "check": "true", "after": [], "from": opened[0]["id"]})
        elif action == "fix":
            d["steps"].append({"id": "%s.fix" % mid, "milestone": mid, "title": "fix the milestone check",
                               "acceptance": "check green", "covers": ["AC-1"], "check": "true", "after": []})
        plan_commit(d, code=action == "replan_code")
    if action in ("found", "found_now"):
        commit()
        flag = "--found-now" if action == "found_now" else "--found"
        subprocess.run(mark + ["done", flag, "the cache needs an eviction policy (AC-1)", "--found", "dark mode"], check=True); ok()
    if action == "split":
        p = os.path.join(mdir, "runtime", "split.json")
        with open(p, "w") as f:
            json.dump({"steps": [{"id": step + ".1", "title": "half one", "acceptance": "a", "covers": ["AC-1"], "check": "true"},
                                 {"id": step + ".2", "title": "half two", "acceptance": "b", "covers": ["AC-1"],
                                  "check": "true", "after": [step + ".1"]}]}, f)
        subprocess.run(mark + ["split", "--plan", p], check=True); ok()
    if action == "denied":
        subprocess.run(mark + ["retry", "--note", "could not run the tool"], check=True)
        print(json.dumps({"session_id": "sess-" + n, "is_error": False, "result": "ok",
                          "permission_denials": [{"tool_name": "Bash", "tool_input": {"command": "x"}}]}))
        sys.exit(0)
    if action == "sleep":
        import time
        time.sleep(60)
        ok()
    if action == "interrupted_by_stop":
        open(os.path.join(os.environ["V1RUS_MISSION_DIR"], "runtime", "stop.request"), "w").close()
        print(json.dumps({"session_id": "sess-" + n, "is_error": True, "result": "interrupted"}))
        sys.exit(130)
    if action == "done_nocommit":
        subprocess.run(mark + ["done"], check=True); ok()
    if action == "commit_silent":              # commits work, never records an outcome
        commit(); ok()
    if action == "retry":
        subprocess.run(mark + ["retry", "--note", "tried X, failed with Y"], check=True); ok()
    if action == "blocked":
        subprocess.run(mark + ["blocked", "--note", "need an API key"], check=True); ok()
    if action == "blocked_halt":
        subprocess.run(mark + ["blocked", "--halt", "--note", "the tree has changes that are not the mission's"],
                       check=True); ok()
    if action == "limit":
        print(json.dumps({"session_id": "sess-" + n, "is_error": True, "subtype": "error_during_execution",
                          "result": "You've hit your session limit · resets 3:45pm", "total_cost_usd": 0.5}))
        sys.exit(1)
    if action == "network":
        print("API Error: Unable to connect to API (ECONNREFUSED)")
        sys.exit(1)
    if action == "auth":
        print(json.dumps({"session_id": "sess-" + n, "is_error": True, "result": "authentication_failed: please log in again"}))
        sys.exit(1)
    if action == "limit_hook":                 # the StopFailure hook recorded a rate limit for this session number
        os.makedirs(os.path.join(mdir, "runtime", "failures"), exist_ok=True)
        with open(os.path.join(mdir, "runtime", "failures", n + ".json"), "w") as f:
            json.dump({"error": "rate_limit", "details": "You've hit your session limit"}, f)
        print(json.dumps({"session_id": "sess-" + n, "is_error": True, "result": "You've hit your session limit"}))
        sys.exit(1)
    if action == "noop_plan":                  # a replan that changes nothing
        with open(os.path.join(mdir, "decisions.md"), "a") as f:
            f.write("PLAN: nothing to change\\n")
        subprocess.run(["git", "add", mdir], check=True)
        subprocess.run(["git", "commit", "-q", "-m", "plan"], check=True)
        subprocess.run(mark + ["done"], check=True); ok()
    if action == "stage_retry":                # red work staged, then a retry
        with open("half.txt", "w") as f:
            f.write("red work\\n")
        subprocess.run(["git", "add", "half.txt"], check=True)
        subprocess.run(mark + ["retry", "--note", "tests red"], check=True); ok()
    if action == "test_output_error":          # an errored session whose text mentions a 5xx-looking number
        print(json.dumps({"session_id": "sess-" + n, "is_error": True, "result": "Ran 512 tests, 3 failed"}))
        sys.exit(1)
    ok()  # silent: ends without an outcome
''')


class MissionCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.proj = base / "proj"
        self.remote = base / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True)
        self.proj.mkdir()
        g = lambda *a: subprocess.run(["git", "-C", str(self.proj)] + list(a), check=True, capture_output=True)
        g("init", "-q", "-b", "main")
        g("config", "user.email", "t@example.com")
        g("config", "user.name", "t")
        (self.proj / "README.md").write_text("x\n")
        g("add", "-A")
        g("commit", "-q", "-m", "init")
        g("remote", "add", "origin", str(self.remote))
        g("checkout", "-q", "-b", "feature/demo")
        self.fake = base / "claude"
        self.fake.write_text(FAKE_CLAUDE)
        self.fake.chmod(0o755)
        self.scenario = base / "scenario.json"
        self.argv_log = base / "argv.log"
        self.argv_log.write_text("")

    def tearDown(self):
        self.tmp.cleanup()

    def mission(self, steps, budget=None, milestones=None, **extra):
        d = self.proj / ".claude" / "tasks" / "demo"
        d.mkdir(parents=True, exist_ok=True)
        (d / "requirements.md").write_text("# Demo\n\n- **AC-1** — works\n- **AC-2** — also works\n")
        data = {"version": 2, "slug": "demo", "branch": "feature/demo", "goal": "demo",
                "milestones": milestones or [milestone("M1")], "steps": steps}
        if budget:
            data["budget"] = budget
        data.update(extra)
        (d / "mission.json").write_text(json.dumps(data))
        subprocess.run(["git", "-C", str(self.proj), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.proj), "commit", "-q", "-m", "plan"], check=True)
        return d

    def run_mission(self, actions, net="up"):
        self.scenario.write_text(json.dumps(actions))
        env = dict(os.environ, V1RUS_MISSION_CLAUDE="%s %s" % (sys.executable, self.fake),
                   FAKE_SCENARIO=str(self.scenario), FAKE_ARGV_LOG=str(self.argv_log),
                   V1RUS_MISSION_FAKE_TIME="1765000000", V1RUS_MISSION_NET_PROBE=net, V1RUS_MISSION_NO_NOTIFY="1")
        for k in ("V1RUS_MISSION", "V1RUS_MISSION_DIR", "V1RUS_MISSION_STEP", "V1RUS_MISSION_SESSION"):
            env.pop(k, None)
        env.pop("FAKE_TOOL_HOME", None)
        r = subprocess.run([sys.executable, str(RUNNER), "run", "demo", "--project", str(self.proj)],
                           env=env, capture_output=True, text=True, timeout=120)
        return r

    def calls(self):
        return [json.loads(l) for l in self.argv_log.read_text().splitlines() if l.strip()]

    def data(self):
        return json.loads((self.proj / ".claude/tasks/demo/mission.json").read_text())

    def task_file(self, name):
        return (self.proj / ".claude/tasks/demo" / name).read_text()

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.proj)] + list(args), check=True, capture_output=True,
                              text=True).stdout.strip()

    def remote_head(self):
        r = subprocess.run(["git", "-C", str(self.remote), "rev-parse", "-q", "--verify", "refs/heads/feature/demo"],
                           capture_output=True, text=True)
        return r.stdout.strip()

    def log(self):
        return (self.proj / ".claude/tasks/demo/runtime/runner.log").read_text()

    def state(self):
        return json.loads((self.proj / ".claude/tasks/demo/runtime/runner.json").read_text())


def sed(expr, path):
    """An edit in place, for GNU and BSD sed alike."""
    return "sed -i.bak '%s' %s && rm %s.bak; " % (expr, path, path)


def step(sid, after=(), check="true", ms="M1"):
    return {"id": sid, "milestone": ms, "title": "do " + sid, "acceptance": sid + " works", "covers": ["AC-1"],
            "after": list(after), "check": check}


def milestone(mid, check="true", **kw):
    return dict({"id": mid, "title": "slice " + mid, "goal": mid + " works", "covers": ["AC-1", "AC-2"],
                 "check": check}, **kw)


class TestRunner(MissionCase):
    def test_happy_path_runs_steps_in_order_then_final_and_pushes(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        r = self.run_mission(["done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "S2", "final"])
        self.assertTrue(all(s["status"] == "done" for s in self.data()["steps"]))
        self.assertEqual(self.data()["final"]["status"], "done")
        self.assertIn("pushed feature/demo", self.log())
        heads = subprocess.run(["git", "-C", str(self.remote), "branch"], capture_output=True, text=True).stdout
        self.assertIn("feature/demo", heads)
        argv = self.calls()[0]["argv"]
        self.assertIn("/v1rus-core:mission-step demo", argv)
        self.assertIn("auto", argv)

    def test_usage_limit_waits_then_resumes_the_same_session(self):
        self.mission([step("S1")])
        r = self.run_mission(["limit", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("usage limit: waiting", self.log())
        second = self.calls()[1]["argv"]
        self.assertIn("--resume", second)
        self.assertEqual(second[second.index("--resume") + 1], "sess-1")
        self.assertEqual(json.loads((self.proj / ".claude/tasks/demo/runtime/runner.json").read_text())["sessions"], 2)

    def test_network_error_resumes_after_network_returns(self):
        self.mission([step("S1")])
        r = self.run_mission(["network", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ended with network", self.log())
        self.assertEqual(self.data()["steps"][0]["status"], "done")

    def test_auth_error_blocks_for_a_human(self):
        self.mission([step("S1")])
        r = self.run_mission(["auth"])
        self.assertEqual(r.returncode, 3)
        self.assertIn("auth", (self.proj / ".claude/tasks/demo/blocker.md").read_text())

    def test_done_without_commit_three_times_blocks_the_step(self):
        self.mission([step("S1")])
        r = self.run_mission(["done_nocommit"] * 3)
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.data()["steps"][0]["status"], "blocked")
        self.assertIn("without a new commit", (self.proj / ".claude/tasks/demo/failed.md").read_text())

    def test_runner_check_overrides_a_false_done(self):
        self.mission([step("S1", check="false")], budget={"attempts_per_step": 2})
        r = self.run_mission(["done", "retry", "retry"])
        self.assertEqual(r.returncode, 3)
        self.assertIn("runner check failed", (self.proj / ".claude/tasks/demo/failed.md").read_text())

    def test_a_blocked_step_whose_dependents_are_all_that_is_left_stops_the_mission(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        r = self.run_mission(["blocked"])
        self.assertEqual(r.returncode, 3)
        self.assertIn("need an API key", (self.proj / ".claude/tasks/demo/blocker.md").read_text())
        self.assertEqual(len(self.calls()), 1)
        self.assertIn("step S1 blocked, 1 step(s) of M1 wait on it", self.log())
        self.assertNotIn("Independent steps continue", self.log())

    def test_a_blocked_step_is_parked_and_independent_steps_continue(self):
        self.mission([step("S1"), step("S2", ["S1"]), step("S3"), step("S4", ["S3"])])
        r = self.run_mission(["blocked", "done", "done"])
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "S3", "S4"])
        st = {s["id"]: s.get("status", "todo") for s in self.data()["steps"]}
        self.assertEqual(st, {"S1": "blocked", "S2": "todo", "S3": "done", "S4": "done"})
        self.assertIn("step S1 parked", self.log())
        self.assertIn("Independent steps continue", self.log())
        self.assertIn("step S1 blocked, 1 step(s) of M1 wait on it", self.log())
        self.assertNotIn("final", [c["step"] for c in self.calls()])

    def test_blocked_with_halt_stops_the_mission_at_once(self):
        self.mission([step("S1"), step("S2")])
        r = self.run_mission(["blocked_halt", "done", "done"])
        self.assertEqual(r.returncode, 3)
        self.assertEqual(len(self.calls()), 1)
        self.assertIn("halts the mission", (self.proj / ".claude/tasks/demo/blocker.md").read_text())
        self.assertIn("mission halted", self.log())

    def test_a_step_without_progress_is_parked_too(self):
        self.mission([step("S1"), step("S2")])
        r = self.run_mission(["done_nocommit"] * 3 + ["done"])
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual([s["status"] for s in self.data()["steps"]], ["blocked", "done"])

    def test_resume_with_a_step_still_blocked_runs_only_what_does_not_need_it(self):
        self.mission([step("S1"), step("S2")])
        self.assertEqual(self.run_mission(["blocked", "blocked"]).returncode, 3)
        d = self.data()
        d["steps"][1]["status"] = "todo"
        (self.proj / ".claude/tasks/demo/mission.json").write_text(json.dumps(d))
        subprocess.run(["git", "-C", str(self.proj), "commit", "-qam", "unblock S2"], check=True)
        n0 = len(self.calls())
        r = self.run_mission(["done"])
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()[n0:]], ["S2"])
        self.assertEqual([s["status"] for s in self.data()["steps"]], ["blocked", "done"])

    def test_retry_then_done_continues(self):
        self.mission([step("S1")])
        r = self.run_mission(["retry", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("tried X", (self.proj / ".claude/tasks/demo/failed.md").read_text())

    def test_bookkeeping_is_committed_and_runtime_ignored(self):
        self.mission([step("S1")])
        self.run_mission(["done", "done"])
        status = subprocess.run(["git", "-C", str(self.proj), "status", "--porcelain"], capture_output=True, text=True).stdout
        self.assertEqual(status.strip(), "")

    def test_stop_request_stops_before_next_session(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        r = self.run_mission(["done_and_stop", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.calls()), 1)
        self.assertIn("mission demo: stopped", self.log())
        self.assertEqual(self.data()["steps"][0]["status"], "done")
        r = self.run_mission(["done", "done"])  # resume picks up at S2
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()][1:], ["S2", "final"])


    def test_replan_inserts_a_step_and_continues(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        r = self.run_mission(["replan", "replan_ok", "done", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "replan:M1", "S1p2", "S1", "S2", "final"])
        self.assertEqual([s["id"] for s in self.data()["steps"]], ["S1p2", "S1", "S2"])
        self.assertIn("plan of M1 revised: +1 steps", self.log())

    def test_replan_that_changes_the_goal_is_rejected_and_restored(self):
        self.mission([step("S1")])
        r = self.run_mission(["replan", "replan_bad"])
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.data()["goal"], "demo")
        self.assertIn("goal was changed", (self.proj / ".claude/tasks/demo/blocker.md").read_text())

    def test_too_many_replans_in_a_row_pause_and_resume_continues(self):
        self.mission([step("S1")], budget={"max_replans": 1, "growth_factor": 5})
        r = self.run_mission(["replan", "replan_ok", "replan"])
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr)
        self.assertIn("mission demo: paused", self.log())
        self.assertEqual(self.state()["pause"]["reason"], "replans")
        r = self.run_mission(["replan_ok", "done", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()][3:], ["replan:M1", "S1p1p2", "S1p1", "S1", "final"])

    def test_replans_with_a_step_done_between_do_not_pause(self):
        # Regression: a long milestone paused after four replans, each followed by steps done (found work,
        # a red milestone check); only replans that follow one another without progress mean a loop.
        self.mission([step("S1")], budget={"max_replans": 1, "growth_factor": 5})
        r = self.run_mission(["replan", "replan_ok", "done", "replan", "replan_ok", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("paused", self.log())
        self.assertEqual([c["step"] for c in self.calls()],
                         ["S1", "replan:M1", "S1p1", "S1", "replan:M1", "S1p2", "S1", "final"])

    def test_milestone_without_steps_is_planned_then_each_milestone_closes(self):
        self.mission([step("S1")], milestones=[milestone("M1"), milestone("M2")], model="sonnet",
                     budget={"close_min_lines": 0})
        r = self.run_mission(["done", "done", "plan", "done", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()],
                         ["S1", "close:M1", "plan:M2", "M2.S1", "M2.S2", "close:M2", "final"])
        ms = self.data()["milestones"]
        self.assertEqual([x["status"] for x in ms], ["done", "done"])
        self.assertTrue(all(x.get("start") and x.get("end") for x in ms))
        self.assertIn("milestone M2 planned: 2 steps", self.log())
        close = self.calls()[1]["argv"]
        self.assertEqual(close[close.index("--model") + 1], "sonnet")

    def test_a_small_milestone_is_reviewed_at_final(self):
        self.mission([step("S1"), step("S2", ms="M2")], milestones=[milestone("M1"), milestone("M2")])
        r = self.run_mission(["done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "S2", "final"])
        self.assertEqual([x.get("review") for x in self.data()["milestones"]], ["final", "final"])
        self.assertIn("milestone M1 review deferred to final", self.log())

    def test_a_step_session_cannot_change_the_plan_files(self):
        self.mission([step("S1")])
        r = self.run_mission(["tamper", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.data()["goal"], "demo")
        self.assertIn("only a planning session may", (self.proj / ".claude/tasks/demo/failed.md").read_text())
        self.assertEqual(self.data()["steps"][0]["status"], "done")

    def test_a_person_edit_after_a_stop_survives_the_plan_file_restore(self):
        d = self.mission([step("S1")])
        old = (d / "mission.json").read_text()
        head = subprocess.run(["git", "-C", str(self.proj), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
        (d / "runtime").mkdir(exist_ok=True)
        (d / "runtime" / "runner.json").write_text(json.dumps({"status": "stopped", "session_start": {
            "step": "S1", "sha": head, "protected": {"mission.json": old, "requirements.md": None,
                                                     "architecture-plan.md": None}}}))
        data = json.loads(old)
        data["budget"] = {"cost_usd": 99}
        (d / "mission.json").write_text(json.dumps(data))
        subprocess.run(["git", "-C", str(self.proj), "commit", "-qam", "raise cap"], check=True)
        r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.data()["budget"], {"cost_usd": 99})
        self.assertNotIn("restored", self.log())

    def test_a_stale_failure_record_does_not_loop_a_resumed_session(self):
        self.mission([step("S1")])
        r = self.run_mission(["limit_hook", "silent", "silent", "silent", "silent", "done", "done"])
        self.assertIn(r.returncode, (0, 3), r.stdout + r.stderr)
        self.assertEqual(self.log().count("usage limit: waiting"), 1)

    def test_test_output_numbers_are_not_a_network_error(self):
        self.mission([step("S1")])
        r = self.run_mission(["test_output_error"] * 3)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertNotIn("network", self.log())

    def test_a_red_milestone_check_blocks_after_its_attempts(self):
        self.mission([step("S1")], milestones=[milestone("M1", check="false")], budget={"max_replans": 10})
        r = self.run_mission(["done"] + ["noop_plan"] * 10)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("check stays red", self.log())

    def test_a_person_commit_while_blocked_survives_a_rejected_plan(self):
        self.mission([step("S1")])
        r = self.run_mission(["replan", "auth"])
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        (self.proj / "fix.txt").write_text("person fix\n")
        subprocess.run(["git", "-C", str(self.proj), "add", "fix.txt"], check=True)
        subprocess.run(["git", "-C", str(self.proj), "commit", "-qm", "person: fix env"], check=True)
        self.run_mission(["replan_ok", "done", "done", "done"])
        self.assertTrue((self.proj / "fix.txt").exists())
        self.assertNotIn("rejected", self.log())

    def git_log(self, *args):
        return subprocess.run(["git", "-C", str(self.proj), "log", "--format=%s"] + list(args),
                              capture_output=True, text=True).stdout.splitlines()

    def test_bookkeeping_joins_the_commit_the_session_made(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        r = self.run_mission(["done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        subjects = self.git_log("feature/demo")
        self.assertFalse([x for x in subjects if x.startswith("[demo] mission: S")], subjects)
        self.assertEqual(subjects[:4], ["[demo] final", "[demo] mission: M1 done", "[demo] S2", "[demo] S1"])
        s1 = json.loads(subprocess.run(["git", "-C", str(self.proj), "show", "HEAD~3:.claude/tasks/demo/mission.json"],
                                       capture_output=True, text=True).stdout)
        self.assertEqual(s1["steps"][0]["status"], "done")
        remote = subprocess.run(["git", "-C", str(self.remote), "rev-parse", "feature/demo"], capture_output=True, text=True)
        self.assertEqual(remote.stdout.strip(), subprocess.run(["git", "-C", str(self.proj), "rev-parse", "HEAD"],
                                                              capture_output=True, text=True).stdout.strip())

    def test_a_folded_outcome_stays_in_the_message(self):
        self.mission([step("S1", check="false")])
        self.run_mission(["done", "blocked"])
        msgs = subprocess.run(["git", "-C", str(self.proj), "log", "--format=%B"], capture_output=True, text=True).stdout
        self.assertIn("Mission: S1 todo", msgs)

    def test_bookkeeping_never_amends_a_commit_another_ref_holds(self):
        self.mission([step("S1")])
        self.scenario.write_text("[]")
        hook = self.proj / ".git" / "hooks" / "post-commit"     # a person's branch at the session's commit
        hook.write_text("#!/bin/sh\ngit branch -f keep HEAD\n")
        hook.chmod(0o755)
        self.run_mission(["done"])
        hook.unlink()
        self.assertIn("[demo] mission: S1 done", self.git_log())

    def test_a_person_commit_during_a_stop_is_never_amended(self):
        self.mission([step("S1")])
        self.run_mission(["interrupted_by_stop"])
        (self.proj / "person.txt").write_text("mine\n")
        subprocess.run(["git", "-C", str(self.proj), "add", "person.txt"], check=True)
        subprocess.run(["git", "-C", str(self.proj), "commit", "-q", "-m", "person fix"], check=True)
        person = subprocess.run(["git", "-C", str(self.proj), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        self.run_mission(["retry"])
        log = subprocess.run(["git", "-C", str(self.proj), "log", "--format=%H"], capture_output=True, text=True).stdout
        self.assertIn(person, log)
        self.assertIn("[demo] mission: S1 todo", self.git_log())

    def test_bookkeeping_without_a_session_commit_is_its_own_commit(self):
        self.mission([step("S1")])
        self.run_mission(["retry", "done", "done"])
        self.assertIn("[demo] mission: S1 todo", self.git_log())

    def test_bookkeeping_never_amends_a_pushed_commit(self):
        self.mission([step("S1")])
        self.run_mission(["done_pushed", "done"])
        self.assertIn("[demo] mission: S1 done", self.git_log())

    def test_folded_bookkeeping_leaves_what_the_session_staged(self):
        self.mission([step("S1")])
        self.run_mission(["done_staged", "interrupted_by_stop"])
        shown = subprocess.run(["git", "-C", str(self.proj), "show", "--name-only", "--format=", "HEAD"],
                               capture_output=True, text=True).stdout
        self.assertNotIn("staged.txt", shown)
        self.assertIn(".claude/tasks/demo/mission.json", shown)
        status = subprocess.run(["git", "-C", str(self.proj), "status", "--porcelain"], capture_output=True, text=True).stdout
        self.assertIn("A  staged.txt", status)

    def test_an_accepted_plan_joins_the_planning_commit(self):
        self.mission([], milestones=[milestone("M1")])
        r = self.run_mission(["plan", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse([x for x in self.git_log() if "accepted" in x])

    def test_bookkeeping_does_not_commit_what_a_session_staged(self):
        self.mission([step("S1")])
        self.run_mission(["stage_retry", "done", "done"])
        shown = subprocess.run(["git", "-C", str(self.proj), "log", "--format=%s", "--name-only", "--grep=mission: S1"],
                               capture_output=True, text=True).stdout
        self.assertNotIn("half.txt", shown)

    def test_stopping_a_blocked_mission_still_resets_its_attempts(self):
        self.mission([step("S1")])
        self.assertEqual(self.run_mission(["done_nocommit"] * 3).returncode, 3)
        subprocess.run([sys.executable, str(RUNNER), "stop", "demo", "--project", str(self.proj)],
                       check=True, capture_output=True)
        d = self.data()
        d["steps"][0]["status"] = "todo"
        (self.proj / ".claude/tasks/demo/mission.json").write_text(json.dumps(d))
        subprocess.run(["git", "-C", str(self.proj), "commit", "-qam", "unblock S1"], check=True)
        n0 = len(self.calls())
        r = self.run_mission(["done_nocommit", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.calls()) - n0, 3)

    def test_final_attempts_are_capped_even_with_commits(self):
        self.mission([step("S1")])
        r = self.run_mission(["done"] + ["commit_silent"] * 10)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()].count("final"), 3)

    def test_an_outcome_recorded_before_the_runner_died_is_applied(self):
        d = self.mission([step("S1")])
        rt = d / "runtime"
        (rt / "outcomes").mkdir(parents=True)
        (rt / "outcomes" / "1.json").write_text(json.dumps({"step": "S1", "verdict": "done", "note": ""}))
        (d.parent.parent.parent / "work.txt").write_text("done\n")
        subprocess.run(["git", "-C", str(self.proj), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.proj), "commit", "-qm", "S1 work"], check=True)
        head = subprocess.run(["git", "-C", str(self.proj), "rev-parse", "HEAD~1"], capture_output=True,
                              text=True, check=True).stdout.strip()
        (rt / "runner.json").write_text(json.dumps({"status": "running", "pid": 999999, "sessions": 1,
            "ms": {"M1": {"planned": True, "sessions": 1}},
            "child_session": {"id": "sess-1", "step": "S1", "n": 1},
            "session_start": {"step": "S1", "sha": head}}))
        r = self.run_mission(["done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["final"])
        self.assertIn("recorded an outcome before the runner stopped", self.log())

    def test_status_survives_a_broken_mission_json(self):
        d = self.mission([step("S1")])
        (d / "mission.json").write_text("{ not json")
        r = subprocess.run([sys.executable, str(RUNNER), "status", "demo", "--project", str(self.proj)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("unreadable", r.stdout)

    def test_one_milestone_has_no_close_session(self):
        self.mission([step("S1")])
        self.run_mission(["done", "done"])
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "final"])

    def test_found_work_is_planned_at_the_end_of_the_milestone(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        r = self.run_mission(["found", "done", "triage", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "S2", "replan:M1", "M1.F1", "final"])
        found = self.data()["found"]
        self.assertEqual([(f["id"], f["status"]) for f in found], [("F1", "planned"), ("F2", "followup")])
        self.assertEqual(self.data()["steps"][-1]["from"], "F1")

    def test_found_now_replans_before_the_next_step(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        r = self.run_mission(["found_now", "triage", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "replan:M1", "S2", "M1.F1", "final"])

    def test_found_work_of_a_rejected_done_is_dropped(self):
        self.mission([step("S1", check="false")], budget={"attempts_per_step": 1})
        r = self.run_mission(["found"])
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.data().get("found", []), [])

    def test_split_runs_the_sub_steps_then_the_parent_check(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        r = self.run_mission(["split", "done", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "S1.1", "S1.2", "S2", "final"])
        self.assertEqual(self.data()["steps"][0]["status"], "split")
        self.assertIn("check S1: true", self.log())

    def test_planning_session_that_writes_code_is_rejected_and_restored(self):
        self.mission([step("S1")])
        r = self.run_mission(["replan", "replan_code"])
        self.assertEqual(r.returncode, 3)
        self.assertFalse((self.proj / "code.txt").exists())
        self.assertIn("changes only the task folder", (self.proj / ".claude/tasks/demo/blocker.md").read_text())
        refs = subprocess.run(["git", "-C", str(self.proj), "for-each-ref", "refs/v1rus-mission"],
                              capture_output=True, text=True).stdout
        self.assertIn("rejected-2", refs)

    def test_a_plan_that_grew_once_goes_on_without_a_person(self):
        self.mission([step("S1")])
        r = self.run_mission(["replan", "plan_big"] + ["done"] * 7)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr + self.log())
        self.assertIn("grew from 1 to 6 steps", self.log())
        self.assertIn("grew from 1 to 6 steps", self.task_file("decisions.md"))
        self.assertNotIn("paused", self.log())
        self.assertEqual(self.state()["growth_accepted"], 1)

    def test_a_plan_that_grows_again_pauses(self):
        self.mission([step("S1")], budget={"growth_factor": 1}, found=[self.found_entry(step="S1")])
        r = self.run_mission(["done", "triage", "replan", "plan_big"])
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr + self.log())
        self.assertIn("the next growth pauses it", self.log())
        self.assertEqual(self.state()["pause"]["reason"], "growth")

    def test_plan_growth_pauses_and_resume_accepts_it(self):
        self.mission([step("S1")], budget={"growth_accepts": 0})
        r = self.run_mission(["replan", "plan_big"])
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr)
        self.assertEqual(self.state()["pause"]["reason"], "growth")
        self.assertIn("grew from 1 to 6 steps", self.log())
        r = self.run_mission(["done"] * 7)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("resumed after a pause (growth)", self.log())

    def test_a_split_is_not_growth(self):
        # Regression: three steps split into five sub-steps each counted as 12 new steps and paused the mission.
        self.mission([step("S1")], budget={"growth_factor": 1})
        r = self.run_mission(["split", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "S1.1", "S1.2", "final"])
        self.assertNotIn("paused", self.log())

    def found_entry(self, **kw):
        return dict({"id": "F1", "milestone": "M1", "now": False, "text": "compact layout at small windows",
                     "status": "open"}, **kw)

    def test_work_the_developer_added_is_not_growth(self):
        # Regression: steps planned for the developer's own request paused the mission as unexpected growth.
        self.mission([step("S1")], budget={"growth_factor": 1}, found=[self.found_entry(by="developer")])
        r = self.run_mission(["done", "triage", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "replan:M1", "M1.F1", "final"])
        self.assertNotIn("paused", self.log())

    def test_found_work_from_a_step_is_still_growth(self):
        self.mission([step("S1")], budget={"growth_factor": 1, "growth_accepts": 0}, found=[self.found_entry(step="S1")])
        r = self.run_mission(["done", "triage"])
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr)
        self.assertEqual(self.state()["pause"]["reason"], "growth")

    def test_red_milestone_check_queues_a_fix(self):
        self.mission([step("S1")], milestones=[milestone("M1", check="test -f work-M1.fix.txt")])
        r = self.run_mission(["done", "fix", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "replan:M1", "M1.fix", "final"])
        self.assertIn("milestone M1 check red", self.log())

    def test_pause_between_milestones(self):
        self.mission([step("S1"), step("S2", ms="M2")], milestones=[milestone("M1"), milestone("M2")],
                     pause_between_milestones=True, budget={"close_min_lines": 0})
        r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr)
        r = self.run_mission(["done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "close:M1", "S2", "close:M2", "final"])

    def test_cost_cap_pauses_until_it_is_raised(self):
        self.mission([step("S1"), step("S2", ["S1"])], budget={"cost_usd": 2})
        r = self.run_mission(["done", "done", "done"])
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr)
        self.assertEqual(len(self.calls()), 2)
        self.assertIn("raise budget.cost_usd", self.log())
        r = self.run_mission(["done"])
        self.assertEqual(r.returncode, 6)
        self.assertEqual(len(self.calls()), 2)

    def test_cost_of_an_interrupted_session_is_kept(self):
        # A resumed conversation reports its cumulative cost: 0.5 before the limit, 1.5 in all after the
        # resume (so 1.0 added), then 1.5 for the final session.
        self.mission([step("S1")])
        self.run_mission(["limit", "done", "done"])
        self.assertEqual(self.state()["cost_usd"], 3.0)
        sessions = sorted(os.listdir(self.proj / ".claude/tasks/demo/runtime/sessions"))
        self.assertEqual(sessions, ["1.2.out", "1.out", "2.out"])

    def test_a_planning_session_resumed_after_its_commit_is_accepted(self):
        self.mission([], milestones=[milestone("M1")])
        r = self.run_mission(["plan_then_limit", "mark_done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("milestone M1 planned: 1 steps", self.log())

    def test_a_planning_session_that_breaks_mission_json_is_undone(self):
        self.mission([step("S1")])
        r = self.run_mission(["replan", "break_json"])
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual(self.data()["goal"], "demo")
        self.assertIn("unreadable", (self.proj / ".claude/tasks/demo/blocker.md").read_text())
        self.assertEqual(self.state()["pending"], "replan:M1")

    def test_files_left_dirty_before_planning_do_not_count_against_it(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        (self.proj / "stray.log").write_text("the developer's, from before the mission\n")
        hook = self.proj / ".git" / "hooks" / "pre-commit"     # the fake commits with `git add -A`
        hook.write_text("#!/bin/sh\ngit reset -q -- stray.log\n")
        hook.chmod(0o755)
        r = self.run_mission(["found_now", "triage", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.proj / "stray.log").exists())

    def test_a_blocked_planning_session_is_undone_and_runs_again_on_resume(self):
        self.mission([step("S1")])
        r = self.run_mission(["replan", "plan_blocked"])
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.data()["goal"], "demo")
        self.assertIn("contradict", (self.proj / ".claude/tasks/demo/blocker.md").read_text())
        r = self.run_mission(["replan_ok", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()][2], "replan:M1")

    def test_a_planning_session_cannot_mark_the_mission_final(self):
        self.mission([step("S1")])
        r = self.run_mission(["replan", "replan_final"])
        self.assertEqual(r.returncode, 3)
        self.assertNotIn("final", self.data())
        self.assertIn("final was changed", (self.proj / ".claude/tasks/demo/blocker.md").read_text())

    def test_raising_the_cost_cap_during_a_cut_off_planning_session(self):
        self.mission([step("S1")], budget={"cost_usd": 2})
        r = self.run_mission(["replan", "limit"])
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr)
        d = self.data()
        d["budget"]["cost_usd"] = 100
        (self.proj / ".claude/tasks/demo/mission.json").write_text(json.dumps(d))
        subprocess.run(["git", "-C", str(self.proj), "commit", "-qam", "raise cap"], check=True)
        r = self.run_mission(["replan_ok", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.data()["budget"]["cost_usd"], 100)

    def test_stop_during_a_pause_keeps_the_rebaseline(self):
        self.mission([step("S1")], budget={"growth_accepts": 0})
        self.assertEqual(self.run_mission(["replan", "plan_big"]).returncode, 6)
        subprocess.run([sys.executable, str(RUNNER), "stop", "demo", "--project", str(self.proj)], check=True,
                       capture_output=True)
        r = self.run_mission(["done"] * 7)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("resumed after a pause (growth)", self.log())

    def test_version_1_is_refused(self):
        self.mission([step("S1")], version=1)
        r = self.run_mission(["done"])
        self.assertEqual(r.returncode, 2)
        self.assertIn("no longer supported", self.log())
        st = subprocess.run([sys.executable, str(RUNNER), "status", "demo", "--project", str(self.proj)],
                            capture_output=True, text=True)
        self.assertIn("legacy v1 mission", st.stdout)

    def test_red_preflight_blocks_before_any_session(self):
        self.mission([step("S1")], preflight="exit 1")
        r = self.run_mission(["done"])
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.calls(), [])
        self.assertIn("preflight", (self.proj / ".claude/tasks/demo/blocker.md").read_text())

    def test_env_sh_reaches_sessions_and_checks(self):
        d = self.mission([step("S1", check='test "$FAKE_TOOL_HOME" = /opt/jdk')], preflight='test -n "$FAKE_TOOL_HOME"')
        (d / "env.sh").write_text("export FAKE_TOOL_HOME=/opt/jdk\n")
        r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls()[0]["tool_home"], "/opt/jdk")

    def test_permission_denials_are_recorded(self):
        self.mission([step("S1")])
        self.run_mission(["denied", "done", "done"])
        self.assertIn("denied 1 tool call(s): Bash", (self.proj / ".claude/tasks/demo/failed.md").read_text())


class TestVerification(MissionCase):
    """A session's `done` is a claim: what the runner itself must see before it counts."""

    def test_final_done_counts_only_with_every_milestone_check_green(self):
        # Green when the milestone ends, red after the final session committed its work.
        self.mission([step("S1")], milestones=[milestone("M1", check="test ! -f work-final.txt")])
        r = self.run_mission(["done"] * 5)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertNotEqual(self.data().get("final", {}).get("status"), "done")
        self.assertEqual([c["step"] for c in self.calls()].count("final"), 3)
        self.assertIn("the check of M1 is red", self.task_file("failed.md"))
        self.assertIn("final verification", self.task_file("blocker.md"))

    def test_final_runs_each_distinct_check_once(self):
        self.mission([step("S1"), step("S2", ms="M2"), step("S3", ms="M3")],
                     milestones=[milestone("M1"), milestone("M2"), milestone("M3", check="test -d .")])
        r = self.run_mission(["done"] * 4)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.log().count("check final, milestone"), 2)
        self.assertIn("check final, milestone M1, M2: true", self.log())

    def test_done_with_uncommitted_files_is_a_retry_and_blocks_after_three(self):
        # `git add -A` of the next session would sweep the file up: keep it out.
        self.mission([step("S1")])
        hook = self.proj / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\ngit reset -q -- staged.txt\n")
        hook.chmod(0o755)
        r = self.run_mission(["done_staged"] * 4)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual(len(self.calls()), 3)
        self.assertEqual(self.data()["steps"][0]["status"], "blocked")
        self.assertIn("staged.txt", self.task_file("blocker.md"))

    def test_uncommitted_files_do_not_pass_a_close_or_final_session(self):
        self.mission([step("S1")], milestones=[milestone("M1"), milestone("M2")], budget={"close_min_lines": 0})
        self.run_mission(["done", "done_staged", "interrupted_by_stop"])
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "close:M1", "close:M1"])
        self.assertIn("staged.txt", self.task_file("failed.md"))
        self.tearDown()
        self.setUp()
        self.mission([step("S1")])
        self.run_mission(["done", "done_staged", "interrupted_by_stop"])
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "final", "final"])

    def test_the_developers_unfinished_files_do_not_count_until_a_session_changes_them(self):
        self.mission([step("S1")])
        (self.proj / "mine.txt").write_text("unfinished\n")
        (self.proj / "мой файл.txt").write_text("unfinished\n")
        (self.proj / "README.md").write_text("edited\n")
        hook = self.proj / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\ngit reset -q -- mine.txt 'мой файл.txt' README.md\n")
        hook.chmod(0o755)
        self.run_mission(["done_edits_mine", "blocked"])
        self.assertIn("mine.txt", self.task_file("failed.md"))
        self.assertNotIn("README.md", self.task_file("failed.md"))
        self.assertNotIn("мой", self.task_file("failed.md"))

    def test_close_needs_a_passing_receipt(self):
        for action, text in (("close_none", "is missing"), ("close_Exit: ESCALATE", "ESCALATE"),
                             ("close_Exit: PASS | ESCALATE", "does not say"), ("close_all good", "no Exit line")):
            with self.subTest(action):
                self.tearDown()
                self.setUp()
                self.mission([step("S1")], milestones=[milestone("M1"), milestone("M2")],
                             budget={"close_min_lines": 0, "attempts_per_step": 1})
                r = self.run_mission(["done", action])
                self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
                self.assertIn(text, self.task_file("failed.md"))

    def test_receipt_forms_that_pass(self):
        with tempfile.TemporaryDirectory() as d:
            m = vm.Mission(d, "x")
            os.makedirs(m.dir)
            for text in ("Exit: PASS", "- **Exit:** PASS", "**Exit**: `PASS`", "Exit: ESCALATE\n\nExit: PASS",
                         "Exit: PASS (1 round)", "Date: 2026-01-01, profile: milestone, rounds: 1, Exit: PASS"):
                Path(m.p("finalize-M1.md")).write_text("# R\n" + text + "\n")
                self.assertIsNone(vm.receipt_problem(m, "M1"), text)
            for text in ("Exit: PASS\nExit: ESCALATE", "Exit: PASS | ESCALATE", "Exit: PASSABLE"):
                Path(m.p("finalize-M1.md")).write_text(text + "\n")
                self.assertIsNotNone(vm.receipt_problem(m, "M1"), text)

    def test_a_plan_that_drops_a_criterion_is_rejected(self):
        self.mission([step("S1"), dict(step("S2"), covers=["AC-2"])], milestones=[milestone("M1", covers=["AC-1"])])
        r = self.run_mission(["replan", "replan_drop"])
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("AC-2: covered before", self.task_file("blocker.md"))
        self.assertEqual(self.data()["steps"][1]["covers"], ["AC-2"])

    def test_the_same_failure_three_times_blocks_despite_commits(self):
        check = "echo \"at $(date +%N) in $(mktemp -u): Expected 3\"; exit 1"
        self.mission([step("S1", check=check)], model="sonnet")
        r = self.run_mission(["done"] * 6)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual(len(self.calls()), 3)
        self.assertIn("The same failure 3 times", self.task_file("blocker.md"))
        self.assertIn("--model", self.calls()[1]["argv"])
        self.assertNotIn("--model", self.calls()[2]["argv"])

    def test_different_failures_do_not_add_up(self):
        check = "n=$(wc -l < work-S1.txt); [ $n -ge 5 ] && exit 0; echo $n | tr 1-5 a-e; exit 1"
        self.mission([step("S1", check=check)])
        r = self.run_mission(["done"] * 6)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_signature_ignores_what_differs_between_runs(self):
        a = "2026-12-23 10:11:12 /tmp/a1/Foo.kt:12: expected x (0xdeadbeef, 3f2a91c0d4) in 1.25s"
        b = "2027-01-02 23:59:01 /tmp/zz/Bar.kt:9: expected x (0xcafe01, 99aa41c0ee) in 14s"
        self.assertEqual(vm.signature("S1", a), vm.signature("S1", b))
        self.assertNotEqual(vm.signature("S1", a), vm.signature("S1", a.replace("expected x", "expected y")))
        self.assertNotEqual(vm.signature("S1", a), vm.signature("S2", a))
        log = "2026-12-23 10:11:%02d,%03d ERROR expected 3 (took %d ms)"
        self.assertEqual(vm.signature("S1", log % (1, 2, 3)), vm.signature("S1", log % (41, 942, 77)))
        for text in ("%d tests failed", "Failed: %d", "%d errors"):
            self.assertNotEqual(vm.signature("S1", text % 5), vm.signature("S1", text % 4), text)

    def test_a_step_needs_a_check_or_a_reason_for_none(self):
        data = {"version": 2, "slug": "s", "goal": "g", "branch": "b", "milestones": [milestone("M1")]}
        bare = {k: v for k, v in step("A").items() if k != "check"}
        self.assertTrue(any("needs a check" in e for e in vm.validate(dict(data, steps=[bare]))))
        self.assertTrue(any("needs a check" in e for e in vm.validate(dict(data, steps=[dict(bare, check=" ")]))))
        self.assertTrue(any("must be a string" in e for e in vm.validate(dict(data, steps=[dict(bare, manual=True)]))))
        self.assertEqual(vm.validate(dict(data, steps=[dict(bare, manual="needs a real device")])), [])
        self.assertEqual(vm.validate(dict(data, steps=[bare]), strict=False), [])

    def test_a_manual_step_is_reported_as_not_verified(self):
        s = dict(step("S1"), manual="needs a real device")
        del s["check"]
        self.mission([s])
        r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Not verified: S1", self.task_file("progress.md"))

    def test_a_mission_started_by_an_older_runner_only_warns_about_missing_checks(self):
        s = step("S1")
        del s["check"]
        d = self.mission([s])
        self.assertEqual(self.run_mission([]).returncode, 2)          # a new one is refused
        (d / "runtime" / "runner.json").write_text(json.dumps({"status": "stopped", "sessions": 0}))
        r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("warning: S1", self.log())


    def test_a_receipt_of_an_earlier_review_does_not_count(self):
        self.mission([step("S1")], milestones=[milestone("M1", check="test ! -f work-close:M1.txt || test -f work-fix.txt"),
                                               milestone("M2")], budget={"close_min_lines": 0})
        self.run_mission(["done", "done", "close_stale", "interrupted_by_stop"])
        self.assertEqual([c["step"] for c in self.calls()], ["S1"] + ["close:M1"] * 3)
        self.assertIn("finalize-M1.md is missing", self.task_file("failed.md"))

    def test_what_a_blocked_step_leaves_does_not_stop_the_others(self):
        self.mission([step("S1"), step("S2"), step("S3")])
        r = self.run_mission(["blocked_wip", "done", "done"])
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual([x["status"] for x in self.data()["steps"]], ["blocked", "done", "done"])
        self.assertIn("mission demo: S1 blocked", self.git("stash", "list"))
        self.assertIn("wip.txt", self.task_file("blocker.md"))

    def test_fewer_failing_tests_is_progress(self):
        self.mission([step("S1", check="n=$(wc -l < work-S1.txt); [ $n -ge 5 ] && exit 0; echo $((50 - n)) tests failed; exit 1")])
        r = self.run_mission(["done"] * 6)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_sessions_own_note_is_not_a_failure_signature(self):
        self.mission([step("S1")])
        r = self.run_mission(["retry_note"] * 4 + ["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_sessions_that_commit_but_never_record_an_outcome_block(self):
        self.mission([step("S1")])
        self.run_mission(["commit_silent"] * 6)
        self.assertEqual(len(self.calls()), 3)
        self.assertEqual(self.data()["steps"][0]["status"], "blocked")

    def test_files_the_developer_adds_while_the_mission_stands_still_do_not_count(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        self.run_mission(["done_and_stop"])
        (self.proj / "devnotes.txt").write_text("mine\n")
        hook = self.proj / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\ngit reset -q -- devnotes.txt\n")
        hook.chmod(0o755)
        r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.calls()), 3)

    def test_a_session_that_only_tidies_up_after_a_refusal_is_accepted(self):
        self.mission([step("S1")])
        r = self.run_mission(["done_staged", "tidy", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "S1", "final"])

    def test_the_reason_of_a_split_manual_step_reaches_the_notes(self):
        s = dict(step("S1"), manual="needs a real device")
        del s["check"]
        self.mission([s])
        r = self.run_mission(["split", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Not verified: S1 ", self.task_file("progress.md"))

    def test_an_unblocked_step_starts_afresh_after_a_stop(self):
        self.mission([step("S1", check="false"), step("S2")])
        self.run_mission(["done"] * 3 + ["done_and_stop"])
        self.assertEqual(self.data()["steps"][0]["status"], "blocked")
        self.assertEqual(self.state().get("failures"), {})

    def later_step(self, sid, why="needs the screen of S2", **kw):
        s = dict(step(sid), later=why, **kw)
        del s["check"]
        return s

    def test_a_step_that_nothing_can_check_yet_waits_for_the_milestone_check(self):
        self.mission([self.later_step("S1"), step("S2", ["S1"])])
        r = self.run_mission(["done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Not proved yet: S1 — needs the screen of S2; the check of M1 proves it", self.task_file("progress.md"))
        self.assertNotIn("Not verified", self.task_file("progress.md"))

    def test_a_red_milestone_check_names_the_steps_nothing_proved_before(self):
        self.mission([self.later_step("S1"), step("S2", ["S1"])], milestones=[milestone("M1", check="test -f work-M1.fix.txt")])
        self.run_mission(["done", "done", "plan_blocked"])
        self.assertIn("Not proved by any check until now, so look there too: S1.", self.task_file("failed.md"))

    def test_a_long_step_check_is_stopped_and_runs_at_the_end_of_the_milestone(self):
        slow = "echo x >> ../slow.log; sleep 2; echo y >> ../slow.log"
        self.mission([step("S1", check=slow), step("S2", ["S1"])], budget={"step_check_min": 0.01})
        r = self.run_mission(["done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "S2", "final"])
        self.assertIn("check S1 stopped after 0.01 min", self.log())
        self.assertIn("check S1, moved to the end of M1", self.log())
        # stopped once with its children, then run in full for the milestone and for the finished work
        self.assertEqual((self.proj.parent / "slow.log").read_text().split(), ["x", "x", "y", "x", "y"])

    def test_a_long_step_check_that_is_red_holds_the_milestone(self):
        self.mission([step("S1", check="sleep 1; echo broken; exit 1")], budget={"step_check_min": 0.005})
        self.run_mission(["done", "plan_blocked"])
        self.assertEqual([c["step"] for c in self.calls()][:2], ["S1", "replan:M1"])
        self.assertIn("broken", self.task_file("failed.md"))
        self.assertNotEqual(self.data()["milestones"][0]["status"], "done")

    def test_the_milestone_check_is_not_repeated_after_a_review_without_fixes(self):
        two = [milestone("M1", check="echo x >> ../m1.log"), milestone("M2")]
        runs = lambda: len((self.proj.parent / "m1.log").read_text().split())
        self.mission([step("S1")], milestones=two, budget={"close_min_lines": 0})
        self.run_mission(["done", "close_receipt_only", "interrupted_by_stop"])
        self.assertIn("nothing changed since; not repeated", self.log())
        self.assertIn("milestone M1 closed", self.log())
        self.assertEqual(runs(), 1)

    def test_the_milestone_check_is_repeated_after_a_review_that_fixed_something(self):
        two = [milestone("M1", check="echo x >> ../m1.log"), milestone("M2")]
        self.mission([step("S1")], milestones=two, budget={"close_min_lines": 0})
        self.run_mission(["done", "done", "interrupted_by_stop"])
        self.assertIn("milestone M1 closed", self.log())
        self.assertEqual(len((self.proj.parent / "m1.log").read_text().split()), 2)

    def test_product_state_sees_everything_but_the_missions_own_notes(self):
        d = self.mission([step("S1")])
        m = vm.Mission(str(self.proj), "demo")
        state = lambda: vm.product_state(m, m.load(), "M1")
        def commit(path, text):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            self.git("add", str(path))
            self.git("commit", "-q", "-m", "x")
        first = state()
        self.assertTrue(first)
        for name in ("progress.md", "finalize-M1.md", "history/M0.md"):
            commit(d / name, "note\n")
        self.assertEqual(state(), first)
        seen = {first}
        for path in (self.proj / "код.txt", d / "check.sh", d / "deep" / "er" / "data.md"):
            commit(path, "1\n")
            self.assertNotIn(state(), seen, path)
            seen.add(state())
        (self.proj / "README.md").write_text("changed\n")
        self.assertNotIn(state(), seen)
        seen.add(state())
        (d / "env.sh").write_text("A=1\n")
        self.assertNotIn(state(), seen)

    def test_a_milestone_proved_by_a_later_one(self):
        self.mission([step("S1"), step("S2", ms="M2")], milestones=[
            milestone("M1", proved_in="M2", unproved="restoring the session needs the server part"), milestone("M2")])
        r = self.run_mission(["done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        notes = self.task_file("progress.md")
        self.assertIn("Not proved yet: milestone M1 — restoring", notes)
        self.assertLess(notes.index("Not proved yet: milestone M1"), notes.index("Proved now: milestone M1"))
        self.assertIn("milestone M1 done; not fully proved until M2", self.log())

    def test_what_a_milestone_may_leave_unproved(self):
        base = {"version": 2, "slug": "s", "goal": "g", "branch": "b", "steps": []}
        def errs(*ms):
            return " ".join(vm.validate(dict(base, milestones=list(ms))))
        open_ = dict(proved_in="M2", unproved="needs the server")
        self.assertEqual(errs(milestone("M1", **open_), milestone("M2")), "")
        self.assertIn("go together", errs(milestone("M1", proved_in="M2"), milestone("M2")))
        self.assertIn("go together", errs(milestone("M1", unproved="later"), milestone("M2")))
        self.assertIn("a later milestone", errs(milestone("M1", **open_)))
        self.assertIn("a later milestone", errs(milestone("M2", **open_)))
        self.assertIn("a later milestone", errs(milestone("M2"), milestone("M1", **open_)))
        self.assertIn("same criteria", errs(milestone("M1", covers=["AC-1"], **open_), milestone("M2", covers=["AC-2"])))
        both = dict(step("A"), later="x", manual="y")
        self.assertIn("not both", " ".join(vm.validate(dict(base, milestones=[milestone("M1")], steps=[both]))))

    def test_a_plan_may_defer_the_proof_of_its_own_milestone_but_not_change_its_check(self):
        before = {"milestones": [milestone("M1", status="active"), milestone("M2")], "steps": [], "found": []}
        def errs(**kw):
            after = json.loads(json.dumps(before))
            after["milestones"][0].update(kw)
            return vm.compare_plans(before, after, "M1"), vm.compare_plans(before, after, "M2")
        own, foreign = errs(proved_in="M2", unproved="needs the server")
        self.assertEqual(own, [])
        self.assertTrue(foreign)
        self.assertTrue(errs(check="true # weaker")[0])

    def test_a_check_that_leaves_a_process_behind_does_not_hang(self):
        self.mission([step("S1", check="sleep 30 & exit 0")])
        t = time.time()
        r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertLess(time.time() - t, 20)

    def test_a_stopped_check_takes_children_in_other_groups_with_it(self):
        self.mission([step("S1")])
        m = vm.Mission(str(self.proj), "demo")
        late = self.proj.parent / "late"
        own = '"%s" -c "import os, subprocess; os.%%s; subprocess.call([\'sh\', \'-c\', \'sleep 2; touch %%%%s\'])"' % sys.executable
        for cmd in (own % "setpgid(0, 0)" + " && true", own % "setsid()" + "; true"):       # macOS has no timeout and setsid commands
            self.assertIsNone(vm.execute(m, cmd % late, 0.01)[0])
        time.sleep(2.5)
        self.assertFalse(late.exists())

    def test_a_long_check_is_stopped_without_ps(self):
        self.mission([step("S1")])
        late = self.proj.parent / "late"
        real = subprocess.run
        def no_ps(cmd, *a, **kw):
            if cmd[0] == "ps":
                raise FileNotFoundError("ps")
            return real(cmd, *a, **kw)
        with mock.patch.object(vm.subprocess, "run", no_ps):
            self.assertIsNone(vm.execute(vm.Mission(str(self.proj), "demo"), "sleep 1; touch %s" % late, 0.005)[0])
        time.sleep(1.2)
        self.assertFalse(late.exists())

    def test_json_with_a_name_that_is_not_utf8_stays_readable(self):
        path = self.proj / "x.json"
        for data in ({"имя": "значение"}, {"caf\udce9.txt": 1}):
            vm.write_json(str(path), data)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), data)
        vm.write_json(str(path), {"имя": 1})
        self.assertIn("имя", path.read_text(encoding="utf-8"))

    @unittest.skipIf(os.name == "nt", "no SIGHUP")
    def test_a_closed_terminal_ends_the_check_too(self):
        self.mission([step("S1")])
        late = self.proj.parent / "late"
        code = ("import importlib.machinery as a, importlib.util as b; l = a.SourceFileLoader('vm', %r); "
                "vm = b.module_from_spec(b.spec_from_loader('vm', l)); l.exec_module(vm); print('up', flush=True); "
                "vm.execute(vm.Mission(%r, 'demo'), 'sleep 2; touch %s', 1)" % (str(RUNNER), str(self.proj), late))
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        p.stdout.readline()
        time.sleep(0.7)
        p.send_signal(signal.SIGHUP)
        self.assertEqual(p.wait(timeout=10), 129)
        p.stdout.close()
        time.sleep(2)
        self.assertFalse(late.exists())

    def test_product_state_sees_ignored_settings_and_task_scripts(self):
        d = self.mission([step("S1")])
        (self.proj / ".gitignore").write_text("local.properties\nbuild/\n")
        (d / "check.sh").write_text("exit 0\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        m = vm.Mission(str(self.proj), "demo")
        m.ensure_runtime()
        state = lambda: vm.product_state(m, m.load(), "M1")
        seen = [state()]
        (d / "runtime" / "x.log").write_text("log")
        self.assertEqual(state(), seen[0])
        for path, text in ((self.proj / "local.properties", "ok"), (self.proj / "local.properties", "bad"), (d / "check.sh", "exit 1")):
            path.write_text(text)
            self.assertNotIn(state(), seen)
            seen.append(state())

    def test_file_names_that_are_not_utf8(self):
        self.mission([step("S1")])
        for name, add in ((b"caf\xe9.txt", True), (b"m\xefne.txt", False)):
            try:
                with open(os.path.join(os.fsencode(str(self.proj)), name), "w") as f:
                    f.write("x")
            except OSError:
                self.skipTest("the file system takes only UTF-8 names")
            if add:
                self.git("add", "-A")
                self.git("commit", "-q", "-m", "x")
        r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_check_broken_by_a_failed_review_holds_a_milestone_too_small_for_another(self):
        self.mission([step("S1")], milestones=[milestone("M1", check="test ! -f work-close:M1.txt"), milestone("M2")],
                     budget={"close_min_lines": 0})
        m = vm.Mission(str(self.proj), "demo")
        self.run_mission(["done", "done_and_stop"])
        d = self.data()
        d["budget"]["close_min_lines"] = 9999
        m.save(d)
        self.git("commit", "-qam", "x")
        self.run_mission(["plan_blocked"])
        self.assertEqual(self.calls()[-1]["step"], "replan:M1")
        self.assertNotEqual(self.data()["milestones"][0]["status"], "done")

    def test_a_red_check_of_a_split_step_holds_the_milestone(self):
        self.mission([step("S1", check="false")])
        r = self.run_mission(["split", "done", "done", "noop_plan", "plan_blocked"])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("check S1, moved to the end of M1", self.log())
        self.assertNotIn("final", [c["step"] for c in self.calls()])

    def test_a_stop_during_a_check_starts_no_session(self):
        self.mission([step("S1")], milestones=[milestone("M1", check="touch .claude/tasks/demo/runtime/stop.request")])
        self.run_mission(["done", "done"])
        self.assertEqual([c["step"] for c in self.calls()], ["S1"])
        self.assertEqual(self.state()["status"], "stopped")

    def test_the_check_that_proves_an_earlier_milestone_may_only_grow(self):
        before = {"milestones": [milestone("M1", status="done", proved_in="M3", unproved="u"), milestone("M2", status="active"),
                                 milestone("M3", check="gate")], "steps": [], "found": []}
        def errs(i, **kw):
            after = json.loads(json.dumps(before))
            after["milestones"][i].update(kw)
            return vm.compare_plans(before, after, "M2")
        self.assertTrue(errs(2, check="true"))
        self.assertEqual(errs(2, check="gate && more 2>&1 && e2e"), [])
        for weak in ("gate && true || true", "gate && x; true", "gate && x &", "gate && "):
            self.assertTrue(errs(2, check=weak), weak)
        before["milestones"][1].update(proved_in="M3", unproved="u")
        after = json.loads(json.dumps(before))
        del after["milestones"][1]["proved_in"], after["milestones"][1]["unproved"]
        self.assertIn("was dropped", " ".join(vm.compare_plans(before, after, "M2")))

    def test_a_final_outcome_survives_a_runner_killed_during_the_checks(self):
        flag = self.proj.parent / "killed"
        check = "test ! -f work-final.txt || test -f %s || { touch %s; kill -9 $PPID; sleep 5; }" % (flag, flag)
        self.mission([step("S1")], milestones=[milestone("M1", check=check)])
        r = self.run_mission(["done", "done"])
        self.assertNotEqual(r.returncode, 0)
        r = self.run_mission([])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "final"])

    def test_a_final_outcome_survives_two_kills(self):
        n = self.proj.parent / "kills"
        check = ("test ! -f work-final.txt || { echo x >> %s; [ $(wc -l < %s) -gt 2 ] || { kill -9 $PPID; sleep 5; }; }" % (n, n))
        self.mission([step("S1")], milestones=[milestone("M1", check=check)])
        self.run_mission(["done", "done"])
        self.run_mission([])
        r = self.run_mission([])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "final"])

    def test_an_applied_outcome_is_not_applied_again_after_a_crash_in_the_push(self):
        self.mission([step("S1")])
        flag = self.proj.parent / "killed"
        hook = self.proj / ".git" / "hooks" / "pre-push"      # kills the runner in the push of the blocked mission
        hook.write_text("#!/bin/sh\ngrep -q 'final verification' .claude/tasks/demo/blocker.md 2>/dev/null || exit 0\n"
                        "test -f %s && exit 0\ntouch %s\nkill -9 $(cat .claude/tasks/demo/runtime/runner.lock)\n" % (flag, flag))
        hook.chmod(0o755)
        self.run_mission(["done"] + ["done_nocommit"] * 3)
        self.assertTrue(flag.exists())
        self.run_mission(["blocked"])
        self.assertNotEqual(self.data().get("final", {}).get("status"), "done")

    def test_a_session_cut_off_by_a_login_error_is_resumed(self):
        self.mission([step("S1")])
        self.assertEqual(self.run_mission(["auth"]).returncode, 3)
        self.run_mission(["done", "done"])
        self.assertIn("--resume", self.calls()[1]["argv"])
        self.assertEqual(self.data()["steps"][0]["status"], "done")

    def test_planning_in_a_project_in_a_subfolder(self):
        self.proj = self.proj / "app"
        self.proj.mkdir()
        self.mission([step("S1")])
        r = self.run_mission(["replan", "replan_ok", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_project_in_a_subfolder_of_the_repository(self):
        sub = self.proj / "app"
        (sub / ".claude/tasks/demo").mkdir(parents=True)
        (sub / ".claude/tasks/demo/notes.md").write_text("x\n")
        (sub / "код.txt").write_text("x\n")
        (self.proj / "top.txt").write_text("x\n")
        got = vm.dirty_product(vm.Mission(str(sub), "demo"))
        self.assertEqual(sorted(got), ["app/код.txt", "top.txt"])
        self.assertTrue(all(got.values()))


class TestPush(MissionCase):
    def test_git_settings_cannot_redirect_or_force_the_push(self):
        self.mission([step("S1")])
        self.git("push", "-q", "origin", "main")
        main = self.git("rev-parse", "main")
        self.git("branch", "-q", "--set-upstream-to=origin/main", "feature/demo")
        self.git("config", "push.default", "upstream")
        self.git("config", "remote.origin.push", "+refs/heads/*:refs/heads/*")
        self.run_mission(["done", "done"])
        self.assertEqual(self.remote_head(), self.git("rev-parse", "HEAD"))
        self.assertEqual(self.git("ls-remote", "origin", "refs/heads/main").split()[0], main)

    def test_a_shared_branch_is_never_pushed(self):
        self.mission([step("S1")], branch="develop")
        self.run_mission(["done", "done"])
        self.assertIn("shared branch", self.log())
        self.assertEqual(self.git("ls-remote", "origin"), "")

    def test_secrets_git_would_not_show_as_text_still_hold_the_push(self):
        token = b"ghp_" + b"a1B2" * 9
        for text in (b"\0" + token, b"50%\r" + token, b"++ " + token, b"plain " + token):
            with self.subTest(text[:6]):
                self.tearDown()
                self.setUp()
                d = self.mission([step("S1")])
                (d / ".gitattributes").write_text("*.md -diff\n")
                (d / "decisions.md").write_bytes(text + b"\n")
                self.git("add", "-A")
                self.git("commit", "-qm", "notes")
                self.run_mission(["blocked"])
                self.assertEqual(self.remote_head(), "")
                self.assertIn("push held", self.log())

    def test_a_long_private_key_in_the_output_is_redacted_as_a_whole(self):
        self.mission([step("S1", check="echo '-----BEGIN PRIVATE KEY-----'; for i in $(seq 60); do echo MIIabc$i; done; "
                                       "echo '-----END PRIVATE KEY-----'; exit 1")])
        self.run_mission(["done", "blocked"])
        self.assertNotIn("MIIabc", self.task_file("failed.md"))

    def test_pushes_after_a_milestone_and_not_after_a_step(self):
        self.mission([step("S1"), step("S2", ["S1"]), step("S3", ms="M2")],
                     milestones=[milestone("M1"), milestone("M2")], pause_between_milestones=True)
        self.run_mission(["done_and_stop"])
        self.assertEqual(self.remote_head(), "")
        r = self.run_mission(["done"])
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr)        # paused before M2
        self.assertEqual(self.remote_head(), self.git("rev-parse", "HEAD"))
        self.assertEqual(self.log().count("] pushed feature/demo"), 1)

    def test_a_blocked_mission_is_pushed(self):
        self.mission([step("S1")])
        self.run_mission(["blocked"])
        self.assertEqual(self.remote_head(), self.git("rev-parse", "HEAD"))

    def test_a_failed_push_does_not_stop_the_mission_and_is_tried_again(self):
        self.mission([step("S1")])
        self.remote.rename(self.remote.with_name("away.git"))
        r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.log().count("push failed:"), 2)
        self.assertIn("push it yourself", self.log())

    def test_a_rejected_push_is_never_forced(self):
        self.mission([step("S1")])
        other = self.git("commit-tree", "HEAD^{tree}", "-m", "someone else's")
        self.git("push", "-q", str(self.remote), other + ":refs/heads/feature/demo")
        r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.remote_head(), other)

    def test_a_secret_in_the_task_folder_holds_the_push(self):
        self.mission([step("S1")])
        r = self.run_mission(["done_secret", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.remote_head(), "")
        self.assertIn("push held: possible secret: access token in .claude/tasks/demo/progress.md", self.log())
        self.assertNotIn("ghp_", self.log())

    def test_a_secret_removed_later_still_holds_the_push(self):
        d = self.mission([step("S1")])
        for text in ("-----BEGIN RSA PRIVATE KEY-----\nabc\n", "clean\n"):
            (d / "decisions.md").write_text(text)
            self.git("add", "-A")
            self.git("commit", "-qm", "notes")
        self.run_mission(["blocked"])
        self.assertEqual(self.remote_head(), "")
        self.assertIn("private key", self.log())

    def test_a_push_by_the_developer_releases_the_hold(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        self.run_mission(["done_secret", "blocked"])
        self.assertEqual(self.remote_head(), "")
        self.git("push", "-q", "origin", "feature/demo")              # looked at it: a false alarm
        self.run_mission([])
        (self.proj / "more.txt").write_text("x\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "more")
        self.run_mission([])
        self.assertEqual(self.remote_head(), self.git("rev-parse", "HEAD"))

    def test_command_output_is_redacted_before_it_is_committed(self):
        token = "ghp_" + "a1B2" * 9
        self.mission([step("S1", check="echo 'token %s'; exit 1" % token)])
        self.run_mission(["done", "blocked"])
        self.assertIn("[redacted: access token]", self.task_file("failed.md"))
        self.assertNotIn(token, self.task_file("failed.md"))

    def test_redact_is_fast_on_long_unbroken_text(self):
        import time
        start = time.time()
        for part in ("a-", "a.", "token", "token=", "secret-", "sk-", "eyJ", "eyJ-", "://a:", "x", "bearer ", "1",
                     "-----BEGIN PRIVATE KEY-----"):
            vm.redact(part * (200000 // len(part)))
        self.assertLess(time.time() - start, 20)

    def test_redact_leaves_ordinary_text(self):
        for text in ("postgres://postgres:postgres@localhost:5432/db", "https://user:password@example.com",
                     "token: src/auth/OAuth2TokenProvider.kt", "secret = SecretStoreConfigurationV2",
                     "sk-learn-compatible-estimator-check", "bearer authentication-with-refresh", "token: string", "the password is checked in LoginScreen.kt:12",
                     "sha 3f2a91c0d4e5b6a7c8d9e0f1a2b3c4d5e6f7a8b9", "https://example.com:8080/a@b",
                     "tokens: color.primary.container.onDark", "sk-learn is fine"):
            self.assertEqual(vm.redact(text), text)
        for text in ("https://me:hunter2@git.corp.dev/x.git", "redis://:hunter2@cache.corp.dev", "sk_live_a1B2c3D4e5F6g7",
                     "postgres://app:S3cr3tPass@db.prod.corp.dev/x", "API_KEY=qWeRtYuIoPaSdFgHjKl7ZxCv",
                     "aws_secret_access_key = wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
                     "aws_secret_access_key = wJ1lrXUt2FEMI/K7MDENG/bPxRfiCY3zzz", "SECRET_KEY=aB3dE5gH7jK9mN1pQ3sT5",
                     "Authorization: Bearer abc123def456ghi789jkl0", "api_token=" + "3f2a91c0d4" * 4,
                     "https://hooks.slack.com/services/T000AAA/B000BBB/abcdefgh"):
            self.assertIn("[redacted", vm.redact(text), text)
        self.assertIn("named secret", vm.redact('api_key = "aB3dE5gH7jK9mN1pQ3sT5"'))


class TestWatch(MissionCase):
    def watch(self, *extra):
        r = subprocess.run([sys.executable, str(RUNNER), "watch", "demo", "--project", str(self.proj),
                            "--interval", "0.05"] + list(extra), capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout

    def write_log(self, lines, status="running", pid=None):
        rt = self.proj / ".claude/tasks/demo/runtime"
        rt.mkdir(parents=True, exist_ok=True)
        (rt / "runner.log").write_text("".join("[2026-12-09 10:00] %s\n" % l for l in lines))
        (rt / "runner.json").write_text(json.dumps({"status": status, "pid": pid or os.getpid(), "sessions": 1}))

    def test_reports_each_step_then_the_end_without_repeats(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        self.write_log(["session 1: step S1", "check S1: true", "step S1 done", "session 2: step S2"])
        rc, out = self.watch()
        self.assertEqual(rc, 0)
        self.assertIn("step S1 done", out)
        self.assertIn("WATCH step:", out)
        self.assertTrue(out.rstrip().endswith("WATCH next: rearm"))
        self.write_log(["session 1: step S1", "check S1: true", "step S1 done", "session 2: step S2",
                        "step S2 done", "mission demo: done — all steps done"], status="done")
        rc, out = self.watch()
        self.assertNotIn("step S1 done", out)
        self.assertIn("WATCH end:", out)
        self.assertTrue(out.rstrip().endswith("WATCH next: finished"))

    def test_problems_only_skips_steps_and_reports_a_wait_once(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        self.write_log(["step S1 done", "network down: retry in 1 min"])
        rc, out = self.watch("--problems-only")
        self.assertIn("WATCH wait:", out)
        self.write_log(["step S1 done", "network down: retry in 1 min", "network down: retry in 2 min",
                        "step S2 blocked: need an API key"])
        rc, out = self.watch("--problems-only")
        self.assertIn("WATCH problem:", out)
        self.assertIn("need an API key", out)

    def test_worst_kind_wins_and_dead_runner_is_reported(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        self.write_log(["step S1 blocked: x", "step S2 done"])
        self.assertIn("WATCH problem:", self.watch()[1])
        dead = subprocess.Popen([sys.executable, "-c", "pass"]); dead.wait()
        self.write_log(["step S1 blocked: x", "step S2 done"], pid=dead.pid)
        rc, out = self.watch()
        self.assertEqual(rc, 1)
        self.assertIn("runner (pid %d) is gone" % dead.pid, out)

    def test_a_pause_ends_the_watch(self):
        self.mission([step("S1")])
        self.write_log(["step S1 done", "plan of M1 revised: +4 steps",
                        "mission demo: paused — the plan of M1 grew from 1 to 5 steps"], status="paused")
        rc, out = self.watch("--problems-only")
        self.assertIn("WATCH pause:", out)
        self.assertTrue(out.rstrip().endswith("WATCH next: finished"))

    def test_after_a_real_run(self):
        self.mission([step("S1")])
        self.run_mission(["done", "done"])
        rc, out = self.watch()
        self.assertIn("WATCH end:", out)
        self.assertIn("1/1 milestones done", out)


class TestRestart(MissionCase):
    def dead_pid(self):
        p = subprocess.Popen([sys.executable, "-c", "pass"]); p.wait()
        return p.pid

    def test_fresh_sessions_get_an_id_and_a_restart_resumes_the_cut_off_one(self):
        self.mission([step("S1"), step("S2", ["S1"])])
        rt = self.proj / ".claude/tasks/demo/runtime"
        rt.mkdir(parents=True)
        (rt / "runner.json").write_text(json.dumps({"status": "running", "pid": self.dead_pid(), "sessions": 1,
                                                    "child_session": {"id": "cut-off", "step": "S1", "n": 1}}))
        r = self.run_mission(["done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        argv = [c["argv"] for c in self.calls()]
        self.assertEqual(argv[0][argv[0].index("--resume") + 1], "cut-off")
        self.assertIn("--session-id", argv[1])
        self.assertIn("resuming that session", self.log())
        self.assertNotIn("child_session", json.loads((rt / "runner.json").read_text()))

    def test_stop_mid_step_then_resume_continues_the_same_session(self):
        self.mission([step("S1")])
        r = self.run_mission(["interrupted_by_stop"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("interrupted by a stop request", self.log())
        first = self.calls()[0]["argv"]
        sid = first[first.index("--session-id") + 1]
        self.run_mission(["done", "done"])
        second = self.calls()[1]["argv"]
        self.assertEqual(second[second.index("--resume") + 1], sid)

    @unittest.skipIf(os.name == "nt", "SIGTERM handling is POSIX")
    def test_sigterm_on_the_runner_interrupts_the_session_and_stops(self):
        import signal, time
        self.mission([step("S1")])
        self.scenario.write_text(json.dumps(["sleep"]))
        env = dict(os.environ, V1RUS_MISSION_CLAUDE="%s %s" % (sys.executable, self.fake),
                   FAKE_SCENARIO=str(self.scenario), FAKE_ARGV_LOG=str(self.argv_log),
                   V1RUS_MISSION_NET_PROBE="up", V1RUS_MISSION_NO_NOTIFY="1")
        for k in ("V1RUS_MISSION", "V1RUS_MISSION_DIR", "V1RUS_MISSION_STEP", "V1RUS_MISSION_SESSION"):
            env.pop(k, None)
        proc = subprocess.Popen([sys.executable, str(RUNNER), "run", "demo", "--project", str(self.proj)],
                                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        rt = self.proj / ".claude/tasks/demo/runtime"
        for _ in range(100):
            if self.argv_log.read_text().strip() and "child_pid" in (rt / "runner.json").read_text():
                break
            time.sleep(0.1)
        child = json.loads((rt / "runner.json").read_text())["child_pid"]
        proc.send_signal(signal.SIGTERM)
        self.assertEqual(proc.wait(timeout=20), 0)
        self.assertFalse(vm.pid_alive(child))
        self.assertEqual(json.loads((rt / "runner.json").read_text())["status"], "stopped")

    def test_step_model_and_mcp_reach_the_session(self):
        self.mission([step("S1"), dict(step("S2", ["S1"]), mcp=True, model="session")], model="sonnet")
        self.run_mission(["done", "done", "done"])
        s1, s2, final = (c["argv"] for c in self.calls())
        self.assertEqual(s1[s1.index("--model") + 1], "sonnet")
        self.assertIn("--strict-mcp-config", s1)
        self.assertNotIn("--model", s2)
        self.assertNotIn("--model", final)
        self.assertNotIn("--strict-mcp-config", s2)
        self.assertIn("--strict-mcp-config", final)
        self.assertTrue(any("model must be" in e for e in vm.validate(
            {"version": 2, "slug": "s", "goal": "g", "branch": "b", "milestones": [milestone("M1")],
             "steps": [dict(step("A"), model="")]})))

    def test_a_step_without_progress_escalates_to_the_session_model(self):
        self.mission([step("S1")], model="sonnet")
        self.run_mission(["done_nocommit", "done", "done"])
        first, second = self.calls()[0]["argv"], self.calls()[1]["argv"]
        self.assertIn("--model", first)
        self.assertNotIn("--model", second)
        self.assertIn("runs on the session's model", self.log())

    def test_stale_session_of_a_finished_step_is_not_resumed(self):
        self.mission([dict(step("S1"), status="done"), step("S2", ["S1"])])
        rt = self.proj / ".claude/tasks/demo/runtime"
        rt.mkdir(parents=True)
        (rt / "runner.json").write_text(json.dumps({"status": "running", "pid": self.dead_pid(), "sessions": 1,
                                                    "child_session": {"id": "old", "step": "S1", "n": 1}}))
        self.run_mission(["done", "done"])
        self.assertNotIn("--resume", self.calls()[0]["argv"])

    def test_stop_without_a_runner_marks_stopped_and_status_says_interrupted(self):
        self.mission([step("S1")])
        rt = self.proj / ".claude/tasks/demo/runtime"
        rt.mkdir(parents=True)
        (rt / "runner.json").write_text(json.dumps({"status": "running", "pid": self.dead_pid(), "sessions": 1}))
        r = subprocess.run([sys.executable, str(RUNNER), "status", "demo", "--project", str(self.proj)],
                           capture_output=True, text=True)
        self.assertIn("interrupted", r.stdout)
        subprocess.run([sys.executable, str(RUNNER), "stop", "demo", "--project", str(self.proj)], check=True,
                       capture_output=True)
        self.assertEqual(json.loads((rt / "runner.json").read_text())["status"], "stopped")

    def test_second_session_does_not_take_over_the_watch(self):
        self.mission([step("S1")])
        rt = self.proj / ".claude/tasks/demo/runtime"
        rt.mkdir(parents=True)
        (rt / "runner.json").write_text(json.dumps({"status": "running", "pid": os.getpid(), "sessions": 1}))
        (rt / "watch.owner.json").write_text(json.dumps({"pid": os.getpid()}))
        env = dict(os.environ, V1RUS_WATCH_OWNER_PID="999999")
        r = subprocess.run([sys.executable, str(RUNNER), "watch", "demo", "--project", str(self.proj)],
                           capture_output=True, text=True, env=env, timeout=30)
        self.assertIn("WATCH owned", r.stdout)

    def session_start(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("V1RUS_MISSION")}
        r = subprocess.run([sys.executable, str(HOOKS)], input=json.dumps(
            {"hook_event_name": "SessionStart", "source": "startup", "cwd": str(self.proj)}),
            capture_output=True, text=True, env=env)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""

    def test_session_start_tells_an_ordinary_session_what_needs_attention(self):
        self.assertEqual(self.session_start(), "")
        self.mission([step("S1")])
        rt = self.proj / ".claude/tasks/demo/runtime"
        rt.mkdir(parents=True)
        state = lambda **kw: (rt / "runner.json").write_text(json.dumps(dict({"sessions": 1}, **kw)))
        state(status="running", pid=os.getpid())
        self.assertIn("no session watches it", self.session_start())
        (rt / "watch.owner.json").write_text(json.dumps({"pid": os.getpid()}))
        self.assertEqual(self.session_start(), "")
        state(status="running", pid=self.dead_pid())
        ctx = self.session_start()
        self.assertIn("was interrupted", ctx)
        self.assertNotIn("restarted", ctx)
        self.assertIn("/v1rus-core:mission resume demo", ctx)
        state(status="paused", pid=self.dead_pid(), pause={"reason": "growth", "milestone": "M1"})
        ctx = self.session_start()
        self.assertIn("is paused", ctx)
        self.assertIn("reason: growth", ctx)
        state(status="done", pid=self.dead_pid())
        self.assertEqual(self.session_start(), "")

    def test_restart_during_a_planning_session_resumes_it_against_the_saved_plan(self):
        d = self.mission([], milestones=[milestone("M1")])
        rt = d / "runtime"
        rt.mkdir(parents=True)
        sha = subprocess.run(["git", "-C", str(self.proj), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        (rt / "plan_before.json").write_text(json.dumps({"session": "plan:M1", "sha": sha, "data": self.data()}))
        half = self.data()
        half["steps"].append(dict(step("M1.S9"), title="written before the cut"))
        (d / "mission.json").write_text(json.dumps(half))          # uncommitted, half-way edit
        (rt / "runner.json").write_text(json.dumps({"status": "running", "pid": self.dead_pid(), "sessions": 1,
                                                    "child_session": {"id": "cut", "step": "plan:M1", "n": 1}}))
        r = self.run_mission(["plan", "done", "done", "done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        first = self.calls()[0]
        self.assertEqual((first["step"], first["argv"][first["argv"].index("--resume") + 1]), ("plan:M1", "cut"))
        self.assertIn("milestone M1 planned: 3 steps", self.log())
        self.assertFalse((rt / "plan_before.json").exists())


def systemd_user_available():
    if not sys.platform.startswith("linux") or not shutil.which("systemd-run") or not shutil.which("systemctl"):
        return False
    r = subprocess.run(["systemctl", "--user", "is-system-running"], capture_output=True, text=True)
    return r.stdout.strip() in ("running", "degraded")


@unittest.skipUnless(systemd_user_available(), "needs systemd-run and a running user systemd manager")
class TestDetach(MissionCase):
    """A host may kill the launching session's cgroup or its whole process tree; the runner must survive."""

    def test_detached_runner_survives_a_killed_launcher_scope(self):
        import time
        self.mission([step("S1")])
        self.scenario.write_text(json.dumps(["sleep"]))
        env = dict(os.environ, V1RUS_MISSION_CLAUDE="%s %s" % (sys.executable, self.fake),
                   FAKE_SCENARIO=str(self.scenario), FAKE_ARGV_LOG=str(self.argv_log),
                   V1RUS_MISSION_NET_PROBE="up", V1RUS_MISSION_NO_NOTIFY="1")
        for k in ("V1RUS_MISSION", "V1RUS_MISSION_DIR", "V1RUS_MISSION_STEP", "V1RUS_MISSION_SESSION",
                  "V1RUS_MISSION_NO_SYSTEMD"):
            env.pop(k, None)
        rt = self.proj / ".claude/tasks/demo/runtime"
        scope = "v1rus-test-launcher-%d" % os.getpid()
        subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "--unit=" + scope, sys.executable,
                        str(RUNNER), "run", "demo", "--project", str(self.proj), "--detach"],
                       env=env, check=True, capture_output=True, timeout=60)
        st = {}
        for _ in range(200):
            if (rt / "runner.json").exists():
                st = json.loads((rt / "runner.json").read_text())
                if st.get("child_pid"):
                    break
            time.sleep(0.1)
        self.assertTrue(st.get("child_pid"), "the runner never started its session")
        # What a host does when it closes the session: SIGKILL everything left in the session's cgroup.
        subprocess.run(["systemctl", "--user", "kill", "--signal=SIGKILL", scope + ".scope"], capture_output=True)
        time.sleep(1)
        self.assertTrue(vm.pid_alive(st["pid"]), "the runner died with the launcher's scope")
        with open("/proc/%d/cgroup" % st["pid"]) as f:
            self.assertNotIn(scope, f.read())
        self.assertIn("user unit", (rt / "runner.log").read_text())

    def tearDown(self):
        self.stop_runner(self.proj / ".claude/tasks/demo/runtime")   # before the project folder is removed
        super().tearDown()

    def stop_runner(self, rt):
        import signal, time
        try:
            st = json.loads((rt / "runner.json").read_text())
        except (OSError, ValueError):
            return
        if st.get("unit"):
            subprocess.run(["systemctl", "--user", "stop", st["unit"]], capture_output=True, timeout=60)
        elif vm.pid_alive(st.get("pid")):
            os.kill(st["pid"], signal.SIGTERM)
            for _ in range(100):
                if not vm.pid_alive(st["pid"]):
                    break
                time.sleep(0.1)


class TestLiveness(MissionCase):
    def runtime(self):
        rt = self.proj / ".claude/tasks/demo/runtime"
        rt.mkdir(parents=True, exist_ok=True)
        return rt

    @unittest.skipIf(os.name == "nt", "flock is POSIX")
    def test_a_reused_pid_without_the_lock_is_not_a_live_runner(self):
        import fcntl
        self.mission([step("S1")])
        rt = self.runtime()
        (rt / "runner.lock").write_text("123")
        m = vm.Mission(str(self.proj), "demo")
        st = {"status": "running", "pid": os.getpid()}      # alive, but not the runner: nobody holds the lock
        self.assertFalse(vm.runner_alive(m, st))
        with open(rt / "runner.lock", "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertTrue(vm.runner_alive(m, st))
        self.assertFalse(vm.runner_alive(m, {"status": "running", "pid": None}))

    @unittest.skipIf(os.name == "nt", "flock is POSIX")
    def test_status_and_watch_report_a_dead_runner_whose_pid_was_reused(self):
        self.mission([step("S1")])
        rt = self.runtime()
        (rt / "runner.lock").write_text("123")
        (rt / "runner.log").write_text("[2026-12-09 10:00] session 1: step S1\n[2026-12-09 10:01] step S1 done\n")
        (rt / "runner.json").write_text(json.dumps({"status": "running", "pid": os.getpid(), "sessions": 1}))
        r = subprocess.run([sys.executable, str(RUNNER), "status", "demo", "--project", str(self.proj)],
                           capture_output=True, text=True)
        self.assertIn("interrupted (runner died", r.stdout)
        r = subprocess.run([sys.executable, str(RUNNER), "watch", "demo", "--project", str(self.proj),
                            "--interval", "0.05"], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 1, r.stdout)          # at once, not after a rearm on the pending step lines
        self.assertIn("step S1 done", r.stdout)
        self.assertIn("WATCH problem: the runner", r.stdout)
        self.assertIn("status interrupted", r.stdout)

    def test_env_snapshot_round_trip_drops_vanished_path_entries(self):
        self.mission([step("S1")])
        m = vm.Mission(str(self.proj), "demo")
        m.ensure_runtime()
        gone = str(self.proj / "no-such-shell-bin")
        path = os.pathsep.join([gone, "/usr/bin"])
        vm.write_env_snapshot(m, {"PATH": path, "FOO": "bar"})
        f = m.r("runner.env")
        if os.name != "nt":
            self.assertEqual(os.stat(f).st_mode & 0o777, 0o600)
        env = vm.read_env_snapshot(f)
        self.assertEqual(env["FOO"], "bar")
        self.assertEqual(env["PATH"], "/usr/bin")

    def test_user_unit_argv_restarts_only_after_a_signal_and_a_normal_exit_drops_the_env(self):
        self.mission([step("S1")])
        m = vm.Mission(str(self.proj), "demo")
        argv = vm.unit_argv(m, "v1rus-mission-demo-0123abcd")
        self.assertEqual(argv[:2], ["systemd-run", "--user"])
        for prop in ("KillMode=mixed", "Restart=on-abnormal", "--collect", "--slice=v1rus-mission.slice",
                     "--working-directory=" + m.project):
            self.assertIn(prop, argv)
        self.assertIn("--env-file", argv)
        self.assertTrue(vm.unit_name("Some Slug/x").startswith("v1rus-mission-Some-Slug-x-"))
        m.ensure_runtime()
        vm.write_env_snapshot(m, {"TOKEN": "x"})
        r = self.run_mission(["blocked"])                    # blocked: a normal exit code, not a signal death
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(m.r("runner.env")))  # tokens do not outlive the run

    def test_detach_refuses_a_second_runner(self):
        self.mission([step("S1")])
        rt = self.runtime()
        (rt / "runner.json").write_text(json.dumps({"status": "running", "pid": os.getpid(), "sessions": 1}))
        env = dict(os.environ, V1RUS_MISSION_NO_SYSTEMD="1")
        r = subprocess.run([sys.executable, str(RUNNER), "run", "demo", "--project", str(self.proj), "--detach"],
                           capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("already running", r.stdout)
        self.assertFalse((rt / "runner.env").exists())

    def test_network_wait_polls_every_minute_and_logs_sparsely(self):
        clock = vm.Clock()
        clock.fake, clock.t = "1", 0.0
        answers = iter([False] * 45 + [True])
        lines = []
        orig = vm.network_up
        vm.network_up = lambda: next(answers)
        try:
            m = vm.Mission(str(self.proj), "demo")
            self.assertTrue(vm.wait_for_network(m, clock, lines.append))
        finally:
            vm.network_up = orig
        self.assertEqual(clock.t, 45 * 60)
        self.assertEqual(len(lines), 2)                       # once at the start, once after 30 min
        self.assertTrue(all(l.startswith("network down:") for l in lines))


class TestUnits(unittest.TestCase):
    def test_looks_like_claude(self):
        for cmd in ("claude --plugin-dir x", "/Users/a/.local/bin/claude", "claude.exe",
                    "node /usr/local/lib/node_modules/@anthropic-ai/claude-code/cli.js",
                    "node /opt/homebrew/bin/claude -p", "C:\\Users\\a\\claude.exe --resume x"):
            self.assertTrue(vm.looks_like_claude(cmd), cmd)
        for cmd in ("zsh", "/bin/bash -c claude", "node server.js", "python3 v1rus-mission watch"):
            self.assertFalse(vm.looks_like_claude(cmd), cmd)

    def test_pid_alive(self):
        self.assertTrue(vm.pid_alive(os.getpid()))
        self.assertFalse(vm.pid_alive(None))
        self.assertFalse(vm.pid_alive("x"))

    def test_validate(self):
        good = {"version": 2, "slug": "s", "goal": "g", "branch": "b", "milestones": [milestone("M1")],
                "steps": [step("A"), step("B", ["A"])]}
        self.assertEqual(vm.validate(good), [])
        self.assertEqual(vm.validate(good, ac={"AC-1", "AC-2"}), [])
        self.assertTrue(any("not in requirements.md" in e for e in vm.validate(good, ac={"AC-2"})))
        self.assertTrue(any("no longer supported" in e for e in vm.validate(dict(good, version=1))))
        self.assertTrue(any("covers" in e for e in vm.validate(dict(good, steps=[dict(step("A"), covers=[])]))))
        self.assertTrue(any("milestone must name" in e for e in vm.validate(dict(good, steps=[step("A", ms="M9")]))))
        self.assertTrue(any("removed step" in e for e in vm.validate(good, removed=["A"])))
        split = dict(good, steps=[dict(step("A"), status="split"), dict(step("A.1"), parent="A"), step("B", ["A"])])
        self.assertEqual(vm.validate(split), [])
        loop = dict(good, steps=[dict(step("A"), status="split"), dict(step("A.1", ["B"]), parent="A"), step("B", ["A"])])
        self.assertIn("step dependencies form a cycle", vm.validate(loop))
        self.assertTrue(any("no sub-steps" in e for e in vm.validate(dict(good, steps=[dict(step("A"), status="split")]))))
        cyc = dict(good, steps=[step("A", ["B"]), step("B", ["A"])])
        self.assertIn("step dependencies form a cycle", vm.validate(cyc))
        bad = dict(good, steps=[{"id": "A"}, step("A")])
        self.assertTrue(any("unique" in e for e in vm.validate(bad)))
        self.assertTrue(any("unknown dependency" in e for e in vm.validate(dict(good, steps=[step("A", ["Z"])]))))
        entry = {"id": "F1", "text": "t", "status": "open"}
        self.assertEqual(vm.validate(dict(good, found=[dict(entry, by="developer")])), [])
        self.assertTrue(any("by is" in e for e in vm.validate(dict(good, found=[dict(entry, by="S1")]))))

    def test_classify(self):
        self.assertEqual(vm.classify("You've hit your session limit · resets 3:45pm"), "rate_limit")
        self.assertEqual(vm.classify("anything", "rate_limit"), "rate_limit")
        self.assertEqual(vm.classify("API Error: Unable to connect to API"), "network")
        self.assertEqual(vm.classify("x", "server_error"), "network")
        self.assertEqual(vm.classify("Your credit balance is too low"), "billing")
        self.assertEqual(vm.classify("authentication_failed"), "auth")
        self.assertEqual(vm.classify("something else entirely"), "other")

    def test_parse_reset(self):
        import datetime as dt
        now = dt.datetime(2026, 12, 9, 14, 0).timestamp()  # Wednesday 14:00 local
        r = dt.datetime.fromtimestamp(vm.parse_reset("limit · resets 3:45pm", now))
        self.assertEqual((r.day, r.hour, r.minute), (9, 15, 45))
        r = dt.datetime.fromtimestamp(vm.parse_reset("resets 9am", now))
        self.assertEqual((r.day, r.hour), (10, 9))
        r = dt.datetime.fromtimestamp(vm.parse_reset("weekly limit · resets Mon 12:00am", now))
        self.assertEqual((r.weekday(), r.hour, r.day), (0, 0, 14))
        self.assertIsNone(vm.parse_reset("no time here", now))

    def test_check_split(self):
        data = {"steps": [step("A"), step("B", ["A"])]}
        sub = lambda i, **kw: dict({"id": "A.%d" % i, "title": "t", "acceptance": "a", "covers": ["AC-1"], "check": "true"}, **kw)
        ok = vm.check_split(dict(data, version=2, slug="s", goal="g", branch="b", milestones=[milestone("M1")]),
                            data["steps"][0], [sub(1), sub(2, after=["A.1"])], None, [])
        self.assertEqual(ok, [])
        errs = lambda subs: " ".join(vm.check_split(data, data["steps"][0], subs, None, []))
        self.assertIn("2-8 sub-steps", errs([sub(1)]))
        self.assertIn("outside the parent", errs([sub(1), sub(2, covers=["AC-2"])]))
        self.assertIn("may depend only", errs([sub(1), sub(2, after=["B"])]))
        self.assertIn("ids are A.1", errs([sub(1), dict(sub(2), id="X")]))
        nested = dict(step("A.1"), parent="A")
        self.assertIn("not split again", " ".join(vm.check_split(data, nested, [sub(1), sub(2)], None, [])))

    def test_next_step_respects_dependencies(self):
        data = {"steps": [dict(step("A"), status="done"), step("C", ["B"]), step("B", ["A"])]}
        self.assertEqual(vm.next_step(data)["id"], "B")


class TestHooks(unittest.TestCase):
    def run_hook(self, event, env_extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith("V1RUS_MISSION")}
        env.update(env_extra)
        r = subprocess.run([sys.executable, str(HOOKS)], input=json.dumps(event), env=env,
                           capture_output=True, text=True)
        return r

    def test_noop_outside_a_mission(self):
        r = self.run_hook({"hook_event_name": "Stop"}, {})
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_stop_blocks_until_outcome_and_guard_protects_mission_json(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"V1RUS_MISSION": "m", "V1RUS_MISSION_DIR": d, "V1RUS_MISSION_SESSION": "1", "V1RUS_MISSION_STEP": "S1"}
            r = self.run_hook({"hook_event_name": "Stop"}, env)
            self.assertEqual(json.loads(r.stdout)["decision"], "block")
            self.assertEqual(self.run_hook({"hook_event_name": "Stop", "stop_hook_active": True}, env).stdout, "")
            os.makedirs(os.path.join(d, "runtime", "outcomes"))
            Path(d, "runtime", "outcomes", "1.json").write_text("{}")
            self.assertEqual(self.run_hook({"hook_event_name": "Stop"}, env).stdout, "")
            r = self.run_hook({"hook_event_name": "PreToolUse",
                               "tool_input": {"file_path": os.path.join(d, "mission.json")}}, env)
            self.assertEqual(r.returncode, 2)
            edit = lambda name, e: self.run_hook({"hook_event_name": "PreToolUse",
                                                  "tool_input": {"file_path": os.path.join(d, name)}}, e).returncode
            self.assertEqual(edit("architecture-plan.md", env), 2)
            for kind in ("replan:M1", "plan:M2"):
                planning = dict(env, V1RUS_MISSION_STEP=kind)
                self.assertEqual(edit("mission.json", planning), 0)
                self.assertEqual(edit("architecture-plan.md", planning), 0)
                self.assertEqual(edit("requirements.md", planning), 2)
            for kind in ("close:M1", "final"):
                self.assertEqual(edit("mission.json", dict(env, V1RUS_MISSION_STEP=kind)), 2)
            self.assertEqual(edit("progress.md", env), 0)
            r = self.run_hook({"hook_event_name": "SessionStart", "source": "compact"}, dict(env, V1RUS_MISSION_STEP="close:M1"))
            self.assertIn("light finalize of milestone M1", r.stdout)
            r = self.run_hook({"hook_event_name": "StopFailure", "error": "rate_limit"}, env)
            self.assertEqual(json.loads(Path(d, "runtime", "failures", "1.json").read_text())["error"], "rate_limit")


if __name__ == "__main__":
    unittest.main()
