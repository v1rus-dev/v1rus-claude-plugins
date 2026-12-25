"""Tests for plugins/v1rus-core/scripts/v1rus-accept on temporary repositories, with shell commands as checks."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ACCEPT = ROOT / "plugins/v1rus-core/scripts/v1rus-accept"
SLUG = "demo"
JUNIT = '<testsuite><testcase classname="C" name="t%d">%s</testcase></testsuite>'


def command(run="./app.sh", output="fine", **kw):
    return dict({"type": "command", "run": run, "proves": "it works", "fails_if": "it does not",
                 "expect": {"output": output}}, **kw)


def tests(run, minimum=1, **kw):
    return command(run, expect={"tests": {"report": "out/*.xml", "min": minimum}}, **kw)


def write_junit(inner="", path="out/r.xml"):
    return "mkdir -p out; echo '%s' > %s" % ((JUNIT % (1, inner)).replace('"', '\\"').replace('\\"', '"'), path)


class AcceptCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        self.proj = self.root / "proj"
        self.proj.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "V1RUS_"))}
        self.env.update(HOME=str(self.root), XDG_CACHE_HOME=str(self.root / "cache"), XDG_CONFIG_HOME=str(self.root / "cfg"),
                        XDG_STATE_HOME=str(self.root / "state"), GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.put("app.sh", "echo broken\n", 0o755)
        self.put(".gitignore", "out/\nlocal.properties\n")
        self.commit("init")
        self.git("checkout", "-q", "-b", "feature/demo")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-C", str(cwd or self.proj)] + list(args), check=True, capture_output=True, text=True,
                              env=self.env).stdout.strip()

    def put(self, rel, text, mode=None, base=None):
        p = (base or self.proj) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        if mode:
            p.chmod(mode)
        return p

    def commit(self, message="x"):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def accept(self, *args, data=None, code=None, cwd=None):
        r = subprocess.run([sys.executable, str(ACCEPT), args[0], SLUG] + list(args[1:]) + ["--project", str(cwd or self.proj)],
                           input=json.dumps(data) if data is not None else None, capture_output=True, text=True, env=self.env, timeout=90)
        self.assertNotIn("Traceback", r.stderr)
        if code is not None:
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r

    @property
    def task(self):
        return self.proj / ".claude/tasks" / SLUG

    @property
    def home(self):
        return self.proj / ".claude/reports" / SLUG

    def contract(self):
        return json.loads((self.task / "acceptance.json").read_text(encoding="utf-8"))

    def save(self, contract):
        self.put(".claude/tasks/demo/acceptance.json", json.dumps(contract))

    def start(self, *checks, flow="light", kind="feature", freeze=True, late=None, language="en", fork=True):
        """Criteria AC-1.. with one list of checks each, frozen and committed."""
        name = "debug.md" if kind == "bugfix" else "requirements.md"
        self.put(".claude/tasks/demo/" + name, "# Demo task\n\n" + "".join("- **AC-%d** — criterion %d\n" % (i + 1, i + 1)
                                                                           for i in range(len(checks))))
        if fork:                                   # what a test committed so far is the state the task starts from
            self.git("branch", "-f", "main", "HEAD")
        self.accept("init", "--kind", kind, "--flow", flow, "--language", language, code=0)
        c = self.contract()
        for crit, x in zip(c["criteria"], checks):
            crit["checks"] = x if isinstance(x, list) else [x]
        self.save(c)
        if freeze:
            if flow == "mission":
                self.review()
            self.accept("freeze", *(["--late", late] if late else []), code=0)
            self.commit("plan")
            if flow == "full" or late and flow == "light":
                self.review()

    def review(self, verdict="ok", code=0):
        self.accept("record", "contract", data={"criteria": [
            {"id": c["id"], "verdict": verdict, "evidence": "app.sh:1", "reason": "r", "better": "b"} for c in self.contract()["criteria"]],
            "missing": []}, code=code)

    def work(self, text="echo fine\n"):
        self.put("app.sh", text, 0o755)
        self.commit("feat")

    def search(self, *found, kind="nearby", code=0, **kw):
        return self.accept("record", kind, data=dict({"scenarios": list(found), "none_because": "" if found else "one script, no other user"}, **kw), code=code)

    def judge(self, mode="full", code=0, nearby=(), changes=(), **verdicts):
        crit = [dict({"id": c["id"], "verdict": "confirmed", "evidence": "ran `./app.sh`"}, **verdicts.get(c["id"].replace("-", "_"), {}))
                for c in self.contract()["criteria"]]
        return self.accept("record", mode, data={"criteria": crit, "nearby": list(nearby), "test_changes": list(changes),
                                                 "headline": "The app works", "summary": ["It says fine."]}, code=code)

    def accepted(self, mode="full"):
        """Everything after the code of an ordinary good task, up to the report."""
        self.search()
        self.search(kind="explore")
        self.judge(mode)
        self.accept("report", code=0)

    def last(self):
        runs = sorted((self.home / "runs").glob("*/result.json"))
        return json.loads(runs[-1].read_text(encoding="utf-8"))

    def report(self):
        return (self.task / "REPORT.md").read_text(encoding="utf-8")


def scenario(sid, run="./app.sh", output="fine", **kw):
    return dict({"id": sid, "direction": "other users", "link": "app.sh:1 -> app.sh:1", "scenario": "scenario " + sid,
                 "check": command(run, output)}, **kw)


class TestFlow(AcceptCase):
    def test_a_good_task_is_finished_only_after_every_stage(self):
        self.start(command())
        self.work("price=1\necho fine\n")
        for step, says in ((lambda: self.accept("run", code=0), "complete `run`"),
                           (self.search, "obvious"), (lambda: self.search(kind="explore"), "non-obvious"),
                           (self.judge, "judgement"), (lambda: self.accept("report", code=0), "a report")):
            r = self.accept("finish", "--check", code=1)
            self.assertIn(says, r.stdout)
            step()
        self.put(".claude/tasks/demo/STATE.md", "# State\n\n- Branch: x\n")
        self.assertIn("finished: The app works", self.accept("finish", code=0).stdout)
        self.assertIn("- Status: finished\n", (self.task / "STATE.md").read_text())
        self.commit("docs: report")
        self.accept("finish", "--check", code=0)          # the report commit does not change the subject
        self.assertNotIn(".claude/reports", self.git("status", "--porcelain", "--untracked-files=all"))
        self.assertEqual(self.git("worktree", "list").count("\n"), 0)

    def test_a_product_commit_after_acceptance_makes_it_stale(self):
        self.start(command())
        self.work()
        self.accept("run", code=0)
        self.accepted()
        self.accept("finish", code=0)
        self.work("echo fine; echo more\n")
        self.assertIn("complete `run`", self.accept("finish", "--check", code=1).stdout)

    def test_the_report_says_what_was_proved_and_what_was_not(self):
        self.start(command(), {"type": "manual", "ask": "Sign in with a finger", "why": "needs a phone"}, language="ru")
        self.put(".claude/tasks/demo/narrative.json", json.dumps({"how": ["wrote <b>it</b>"], "technical": []}))
        self.put(".claude/tasks/demo/decisions.md", "- ASSUMPTION: one user — simple — change it\n")
        self.work()
        self.accept("run", code=3)
        self.accepted()
        text = self.report()
        for part in ("# The app works", "Готово, ждёт вас", "1 из 2", "Sign in with a finger", "ASSUMPTION: one user",
                     "со слов автора", r"wrote \<b\>it\</b\>", "criterion 1"):
            self.assertIn(part, text)
        self.assertIn("waiting for you (1)", self.accept("finish", code=3).stdout)

    def test_the_developers_answers(self):
        self.start([command(), {"type": "manual", "ask": "Look", "why": "eyes"}])
        self.work()
        self.accept("run", code=3)
        self.accepted()
        self.accept("finish", code=3)
        self.accept("answer", "AC-1.2", "ok", "--note", "looks right", code=0)
        self.assertIn("Done", self.report())
        self.accept("answer", "AC-1.2", "wrong", "--note", "crooked")
        self.assertIn("crooked", self.report())
        self.accept("finish", "--check", code=1)
        self.accept("answer", "AC-9", "ok", code=4)

    def test_an_accepted_risk_is_shown_and_waits(self):
        self.start(command())
        self.work("echo other\n")
        self.accept("run", code=2)
        self.accepted()
        self.accept("finish", code=2)
        self.accept("answer", "AC-1", "accept-risk", "--note", "ship it", code=3)
        self.assertIn("Accepted risks", self.report())

    def test_works_in_a_worktree_and_the_evidence_outlives_it(self):
        self.start(command())
        self.work()
        self.git("checkout", "-q", "main")
        tree = self.root / "tree"
        self.git("worktree", "add", "-q", str(tree), "feature/demo")
        self.accept("run", code=0, cwd=tree)
        self.git("worktree", "remove", "--force", str(tree))
        self.assertTrue(list((self.home / "runs").glob("*/logs/AC-1.1.log")))

    def test_a_project_in_a_subfolder(self):
        self.proj = self.proj / "sub"
        self.put("app.sh", "echo fine\n", 0o755)
        self.commit("sub")
        self.start(command())
        self.work("echo fine; echo 2\n")
        self.accept("run", code=0)
        self.accepted()
        self.accept("finish", code=0)


class TestRun(AcceptCase):
    def verdict(self, check, app="echo fine\n", code=None):
        self.start(check)
        self.work(app)
        self.accept("run", code=code)
        return self.last()["checks"][0]

    def test_verdicts_of_an_output_check(self):
        for app, verdict, code in (("echo fine\n", "pass", 0), ("echo fine; exit 3\n", "fail", 1), ("echo hm\n", "error", 2)):
            with self.subTest(app=app):
                self.assertEqual(self.verdict(command(), app, code)["verdict"], verdict)
                self.tearDown()
                self.setUp()

    def test_verdicts_of_a_test_report(self):
        ok, bad, skipped = write_junit(), write_junit('<failure message="expected 1"/>'), write_junit("<skipped/>")
        for run, verdict in ((ok, "pass"), (bad + "; exit 1", "fail"), (bad, "fail"), (skipped, "error"), ("echo nothing", "error"),
                             (ok + "; exit 1", "error"), ("echo compile error; exit 1", "error")):
            with self.subTest(run=run):
                self.assertEqual(self.verdict(tests(run))["verdict"], verdict)
                self.tearDown()
                self.setUp()

    def test_a_stale_report_does_not_count(self):
        self.git("rm", "-q", "--cached", ".gitignore")
        self.put(".gitignore", "")
        self.put("out/old.xml", JUNIT % (1, ""))
        self.commit("committed report")
        self.assertEqual(self.verdict(tests("echo hi"))["verdict"], "error")

    def test_a_timeout_is_an_error_and_leaves_no_copy(self):
        self.put(".claude/acceptance.config.json", json.dumps({"timeout_min": 0.01}))
        self.commit("cfg")
        row = self.verdict(command("sleep 30"), code=2)
        self.assertIn("stopped after", row["reason"])
        self.assertEqual(self.git("worktree", "list").count("\n"), 0)

    def test_files_only_in_the_working_tree_cannot_help(self):
        self.start(command("cat helper.txt"))
        self.work()
        self.put("helper.txt", "fine\n")
        self.accept("run", code=1)                          # the copy has no such file
        self.put("app.sh", "echo almost fine\n")
        self.assertIn("uncommitted product files: app.sh", self.accept("run", code=4).stderr)

    def test_a_disposable_check(self):
        self.start(command("bash probe/p.sh", disposable=["probe/p.sh"]))
        self.work()
        self.assertIn("missing", self.accept("run", code=2).stdout)
        self.put("disposable/probe/p.sh", "./app.sh\n", base=self.home)
        self.accept("run", code=0)
        self.assertFalse((self.proj / "probe").exists())
        self.accepted()
        self.accept("finish", code=0)
        self.put("disposable/probe/p.sh", "echo fine\n", base=self.home)
        self.accept("finish", "--check", code=1)            # another check now, never run

    def test_a_disposable_file_never_replaces_a_tracked_one(self):
        self.start(command(disposable=["app.sh"]))
        self.work("echo hm\n")
        self.put("disposable/app.sh", "echo fine\n", 0o755, base=self.home)
        self.assertIn("tracked", self.accept("run", code=2).stdout)

    def test_a_check_that_failed_on_the_same_code_is_flaky(self):
        flag = self.root / "flag"
        self.start(command("test -e %s && ./app.sh" % flag))
        self.work()
        self.accept("run", code=1)
        flag.write_text("")
        self.assertIn("flaky", self.accept("run", code=1).stdout)
        self.assertIn("flaky", self.accept("run", "--confirm", code=1).stdout)
        self.work("echo fine # fixed\n")
        self.accept("run", code=0)

    def test_an_amended_command_is_not_flaky(self):
        self.start(command("./app.sh | grep nope"), flow="full")
        self.work()
        self.accept("run", code=1)
        c = self.contract()
        c["version"] = 2
        c["criteria"][0]["checks"][0]["run"] = "./app.sh"
        c["amendments"].append({"version": 2, "criterion": "AC-1", "reason": "looked for the wrong word"})
        self.save(c)
        self.commit("amend")
        self.accept("run", code=0)

    def test_setup_and_copied_files_need_an_approval_and_are_redacted(self):
        self.put(".claude/acceptance.config.json", json.dumps({"setup": "echo ready > ready.txt", "copy": ["local.properties"]}))
        self.git("add", "-A")
        self.git("-c", "user.email=other@example.com", "commit", "-q", "-m", "cfg of a colleague")
        self.put("local.properties", "sdk.token=abcdefgh12345\n")
        self.start(command("cat ready.txt local.properties && ./app.sh"))
        self.work()
        self.assertIn("approve", self.accept("run", code=4).stderr)
        self.accept("approve", code=0)
        self.accept("run", code=0)
        log = next((self.home / "runs").glob("*/logs/AC-1.1.log")).read_text()
        self.assertIn("ready", log)
        self.assertNotIn("abcdefgh12345", log)

    def test_env_sh_of_someone_else_needs_an_approval(self):
        self.start(command('echo "$WORD"'))
        self.put(".claude/tasks/demo/env.sh", "export WORD=fine\n")
        self.work()
        self.accept("run", code=0)
        self.put(".claude/tasks/demo/env.sh", "export WORD='fine too'\n")
        self.git("add", "-A")
        self.git("-c", "user.email=other@example.com", "commit", "-q", "-m", "theirs")
        self.assertIn("env.sh", self.accept("run", code=4).stderr)

    def test_a_private_key_is_never_copied(self):
        self.put(".claude/acceptance.config.json", json.dumps({"copy": ["app.keystore"]}))
        self.commit("cfg")
        self.start(command())
        self.work()
        self.accept("approve", code=0)
        self.assertIn("never copied", self.accept("run", code=4).stderr)

    def test_an_obstacle_counts_only_when_the_acceptor_confirms_it(self):
        self.start([command(obstacle="no device here; tried the emulator")])
        self.work()
        self.accept("run", code=3)
        self.accepted()
        self.assertIn("has not confirmed the obstacle", self.accept("finish", "--check", code=1).stdout)
        self.judge(AC_1={"verdict": "obstacle", "reason": "right"})
        self.accept("report", code=0)
        self.accept("finish", code=3)

    def test_only_the_last_runs_keep_their_logs(self):
        self.start(command())
        self.work()
        for _ in range(5):
            self.accept("run", code=0)
        self.assertEqual(len(list((self.home / "runs").glob("*/logs"))), 3)
        self.assertEqual(len(list((self.home / "runs").glob("*/result.json"))), 5)

    def test_a_copy_of_a_dead_run_is_removed(self):
        self.start(command())
        self.work()
        self.accept("run", code=0)
        cache = next((self.root / "cache/v1rus/accept").iterdir())
        dead = subprocess.Popen(["true"])
        dead.wait()
        self.git("worktree", "add", "-q", "--detach", str(cache / ("%d-0" % dead.pid)))
        self.accept("run", code=0)
        self.assertEqual(list(cache.iterdir()), [])

    def test_a_submodule_is_there(self):
        lib = self.root / "lib"
        lib.mkdir()
        self.git("init", "-q", "-b", "main", cwd=lib)
        self.put("word.txt", "fine\n", base=lib)
        self.git("add", "-A", cwd=lib)
        self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "x", cwd=lib)
        self.put("gitconfig", "[protocol \"file\"]\n\tallow = always\n", base=self.root)
        self.env["GIT_CONFIG_GLOBAL"] = str(self.root / "gitconfig")
        self.env.pop("GIT_CONFIG_SYSTEM")
        self.put(".gitconfig", "[protocol \"file\"]\n\tallow = always\n", base=self.root)
        self.git("submodule", "add", "-q", str(lib), "lib")
        self.commit("sub")
        self.start(command("cat lib/word.txt"))
        self.work()
        self.accept("run", code=0)


class TestRed(AcceptCase):
    def bug(self, red, fixed="echo fine\n", check="bash t.sh"):
        self.start(command(check, red=red), kind="bugfix")
        self.put("t.sh", 'got=$(./app.sh); [ "$got" = fine ] || { echo "expected fine but was $got"; exit 1; }; echo fine\n')
        self.work(fixed)

    def test_the_test_fails_on_the_base_for_the_recorded_reason(self):
        self.bug({"mode": "base", "overlay": ["t.sh"], "match": "expected fine but was broken"})
        self.accept("run", code=0)
        self.assertTrue(self.last()["checks"][0]["red"]["proved"])
        first = self.last()["checks"][0]["red"]["log"]
        self.accept("run", code=0)
        self.assertEqual(self.last()["checks"][0]["red"]["log"], first)      # not proved twice
        self.accepted()
        self.assertIn("fails without the fix", self.report())

    def test_another_reason_is_no_proof(self):
        self.bug({"mode": "base", "overlay": ["t.sh"], "match": "was null"})
        self.assertIn("another reason", self.accept("run", code=2).stdout)

    def test_a_test_missing_on_the_base_is_no_proof(self):
        self.bug({"mode": "base", "match": "expected fine but was broken"})
        self.assertIn("another reason", self.accept("run", code=2).stdout)

    def test_a_test_that_passes_without_the_fix_is_no_proof(self):
        self.bug({"mode": "base", "overlay": ["t.sh"], "match": "expected"}, check="./app.sh && echo fine")
        self.assertIn("passes too", self.accept("run", code=2).stdout)

    def test_revert_by_files(self):
        self.bug({"mode": "revert", "restore": ["app.sh"], "match": "was broken"})
        self.accept("run", code=0)

    def test_revert_by_patch(self):
        self.bug({"mode": "revert", "patch": "red.patch", "match": "was broken"})
        self.put(".claude/tasks/demo/red.patch", self.git("diff", "HEAD", "HEAD~1", "--", "app.sh") + "\n")
        self.commit("patch")
        self.accept("run", code=0)

    def test_a_pending_red_is_not_proved_until_it_is_filled(self):
        self.bug({"mode": "pending"})
        self.assertIn("red is pending", self.accept("run", code=1).stdout)
        c = self.contract()
        c["version"] = 2
        c["criteria"][0]["checks"][0]["red"] = {"mode": "base", "overlay": ["t.sh"], "match": "was broken"}
        c["amendments"].append({"version": 2, "criterion": "AC-1", "reason": "planned"})
        self.save(c)
        self.commit("amend")
        self.accept("run", code=0)
        self.accepted()
        self.accept("finish", code=0)


class TestContract(AcceptCase):
    def invalid(self, says, *checks, **kw):
        self.start(*checks, freeze=False, **kw)
        self.assertIn(says, self.accept("validate", code=4).stderr)
        self.tearDown()
        self.setUp()

    def test_rules(self):
        for says, check in (("cannot fail", command("npm test || true")), ("cannot fail", command("npm test; exit 0")),
                            ("background", command("server & ./app.sh")), ("guards", command("git push --force")),
                            ("expect", {k: v for k, v in command().items() if k != "expect"}), ("matches empty", command(output=".*")),
                            ("needs report", command(expect={"tests": {"report": "/abs/*.xml"}})), ("proves is missing", command(proves="")),
                            ("why is missing", {"type": "manual", "ask": "look"}), ("type is one of", {"type": "trust me"}),
                            ("pending is for missions", {"type": "pending", "milestone": "M1"}), ("disposable", command(disposable=["../x"])),
                            ("only illustrations", {"type": "evidence", "proves": "a", "fails_if": "b", "gate": False}),
                            ("has no check", [])):
            with self.subTest(says=says):
                self.invalid(says, check)
        self.invalid("needs a check with `red`", command(), kind="bugfix")

    def test_allowed_shell(self):
        self.start(command("cd . && ./app.sh 2>&1 | grep 'a & b' > /dev/null || exit 1"), freeze=False)
        self.accept("validate", code=0)

    def test_criteria_must_match_the_requirements(self):
        self.start(command(), freeze=False)
        self.put(".claude/tasks/demo/requirements.md", "- **AC-2** — other\n")
        err = self.accept("validate", code=4).stderr
        self.assertIn("AC-2: in the requirements", err)
        self.assertIn("AC-1: in the contract", err)

    def test_the_code_comes_after_the_contract(self):
        self.start(command(), freeze=False)
        self.put("app.sh", "echo fine\n")
        self.assertIn("changed before the contract: app.sh", self.accept("freeze", code=4).stderr)
        self.accept("freeze", "--late", "it grew", code=0)
        self.work()
        self.accept("run", code=0)
        self.accepted()
        self.assertIn("not reviewed this version", self.accept("finish", code=1).stdout)
        self.review()
        self.accept("report", code=0)
        self.accept("finish", code=0)
        self.assertIn("it grew", self.report())

    def test_a_mission_starts_only_with_an_accepted_contract(self):
        self.put(".claude/tasks/demo/mission.json", json.dumps({"milestones": [{"id": "M1"}]}))
        self.start(command(milestone="M1"), flow="mission", freeze=False)
        self.accept("freeze", code=4)
        self.review("reject", code=1)
        self.accept("freeze", code=4)
        self.review()
        self.accept("freeze", code=0)

    def test_a_silent_change_is_refused_and_an_amendment_needs_a_review(self):
        self.start(command(), command(), flow="full")
        self.work()
        c = self.contract()
        c["criteria"][0]["checks"][0]["run"] = "echo fine"
        self.save(c)
        self.commit("weaker")
        self.assertIn("without a new version", self.accept("run", code=4).stderr)
        c["version"] = 2
        self.save(c)
        self.assertIn("no entry in amendments", self.accept("validate", code=4).stderr)
        c["amendments"] = [{"version": 2, "criterion": "AC-2", "reason": "typo"}]
        self.save(c)
        self.commit("amended")
        self.accept("run", code=0)
        self.accepted("final")
        self.assertIn("not reviewed this version", self.accept("finish", code=1).stdout)
        self.review()
        self.accept("report", code=0)
        self.accept("finish", code=0)
        text = self.report()
        self.assertIn("**AC-1**, v2 — ?", text)             # the change nobody named
        self.assertIn("was: ./app.sh", text)

    def test_a_secret_in_the_task_folder(self):
        self.start(command(), freeze=False)
        self.put(".claude/tasks/demo/notes.md", "one\nused ghp_" + "a1B2" * 9 + "\n")
        err = self.accept("freeze", code=4).stderr
        self.assertIn("notes.md:2", err)
        self.assertNotIn("a1B2", err)

    def test_slugs_and_paths(self):
        for slug in ("../x", "A", "", "x/y"):
            r = subprocess.run([sys.executable, str(ACCEPT), "validate", slug, "--project", str(self.proj)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 4, slug)


class TestBase(AcceptCase):
    def base(self):
        self.accept("run")
        return self.last()["base"]

    def test_the_base_after_a_merge_a_rebase_and_a_squash(self):
        start = self.git("rev-parse", "HEAD")
        self.start(command())
        self.work()
        self.assertEqual(self.base(), start)
        self.git("checkout", "-q", "main")
        self.put("other.txt", "x")
        self.commit("other work")
        newer = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "feature/demo")
        self.assertEqual(self.base(), start)
        self.git("branch", "merged")
        self.git("rebase", "-q", "main")
        self.assertEqual(self.base(), newer)
        self.git("checkout", "-q", "merged")
        self.git("merge", "-q", "--no-edit", "main")
        self.assertEqual(self.base(), newer)
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--squash", "merged")
        self.commit("squashed")
        self.git("checkout", "-q", "merged")
        self.assertEqual(self.base(), newer)


class TestNearby(AcceptCase):
    def ready(self, app="echo fine\n"):
        self.put("old.sh", "echo old broken; exit 1\n", 0o755)
        self.put("menu.sh", "./app.sh > /dev/null; echo menu\n", 0o755)
        self.commit("before")
        self.start(command())
        self.work(app)
        self.accept("run", code=0)

    def test_a_regression_a_known_problem_and_a_good_one(self):
        self.ready("echo fine; [ $# = 0 ] || exit 1\n")
        self.search(scenario("N-1"), scenario("N-2", "./old.sh", "good"), scenario("N-3", "./app.sh x | grep .", "broken|fine"))
        self.search(kind="explore")
        self.accept("run", "--nearby", code=1)
        rows = {c["label"]: c["verdict"] for c in self.last()["checks"]}
        self.assertEqual(rows, {"N-1": "pass", "N-2": "pre_existing", "N-3": "fail"})
        self.judge(nearby=[{"id": "N-%d" % i, "verdict": "confirmed", "evidence": "`x y`"} for i in (1, 2, 3)])
        self.accept("report", code=0)
        self.assertIn("N-3 is fail", self.accept("finish", code=1).stdout)
        self.assertIn("Problems from before", self.report())

    def test_a_known_problem_does_not_lower_the_verdict(self):
        self.ready()
        self.search(scenario("N-1", "./old.sh", "good"))
        self.search(kind="explore")
        self.accept("run", "--nearby", code=0)
        self.judge(nearby=[{"id": "N-1", "verdict": "confirmed", "evidence": "old.sh:1"}])
        self.accept("report", code=0)
        self.accept("finish", code=0)

    def test_every_scenario_must_be_run_and_judged(self):
        self.ready()
        self.search(scenario("N-1"))
        self.search({"id": "E-1", "hypothesis": "two at once", "scenario": "s", "check": {"type": "manual", "ask": "try", "why": "timing"}}, kind="explore")
        self.assertIn("were not run", self.judge(code=4).stderr)
        self.accept("run", "--nearby", code=3)
        self.judge()                                          # what the script ran and saw pass needs no words
        self.assertEqual([r["by"] for r in json.loads((self.home / "reviews/full.json").read_text())[-1]["nearby"]], ["script", "script"])
        self.accept("report", code=0)
        self.accept("finish", code=3)
        self.search(scenario("N-1", "./menu.sh", "menu"))     # another list needs another run
        self.assertIn("run --nearby", self.accept("finish", "--check", code=1).stdout)

    def test_a_scenario_needs_a_link(self):
        self.ready()
        self.assertIn("link", self.search(scenario("N-1", link="somewhere"), code=4).stderr)
        self.assertIn("at most 5", self.search(*[scenario("N-%d" % i) for i in range(1, 8)], code=4).stderr)
        self.assertIn("none_because", self.search(none_because="", code=4).stderr)


class TestAcceptor(AcceptCase):
    def ready(self):
        self.start(command())
        self.work()
        self.accept("run", code=0)
        self.search()
        self.search(kind="explore")

    def test_it_lowers_and_never_raises(self):
        self.ready()
        self.judge(AC_1={"verdict": "not_proved", "reason": "the check looks at the wrong word"})
        self.accept("report", code=0)
        self.assertIn("wrong word", self.accept("finish", code=1).stdout)
        self.work("echo nothing\n")
        self.accept("run", code=2)
        self.accepted()                                     # "confirmed" over a red check
        self.accept("finish", code=2)

    def test_evidence_is_required(self):
        self.ready()
        self.assertIn("evidence", self.judge(AC_1={"evidence": "I am sure"}, code=4).stderr)
        self.assertIn("names no obstacle", self.judge(AC_1={"verdict": "obstacle", "reason": "x"}, code=4).stderr)

    def test_changed_tests_are_listed_and_judged(self):
        self.put("tests/test_a.py", "def test_a():\n    assert f() == 1\n    assert g()\n")
        self.put("tests/test_b.py", "def test_b():\n    assert h()\n")
        self.put("tests/__snapshots__/a.snap", "1")
        self.put("package.json", "{}")
        self.commit("tests")
        self.start(command())
        self.put("tests/test_a.py", "@unittest.skip('later')\ndef test_a():\n    assert f() == 1\n")
        (self.proj / "tests/test_b.py").unlink()
        self.put("tests/__snapshots__/a.snap", "2")
        self.put("tests/test_new.py", "assert 1\n")
        self.put("package.json", '{"a": 1}')
        self.work()
        self.accept("run", code=0)
        self.search()
        self.search(kind="explore")
        found = {t["path"]: t for t in json.loads(self.accept("brief", "full", code=0).stdout)["test_changes"]}
        self.assertEqual(sorted(found), ["package.json", "tests/__snapshots__/a.snap", "tests/test_a.py", "tests/test_b.py"])
        self.assertIn("1 new skip", found["tests/test_a.py"]["what"])
        self.assertIn("1 assertion(s) fewer", found["tests/test_a.py"]["what"])
        self.assertIn("deleted", found["tests/test_b.py"]["what"])
        self.assertIn("test_changes must judge", self.judge(code=4).stderr)
        judged = [{"id": t["id"], "verdict": "justified", "reason": "asked for", "evidence": "app.sh:1"} for t in found.values()]
        judged[0].update(verdict="unjustified", reason="hides a failure")
        self.judge(changes=judged)
        self.accept("report", code=0)
        self.assertIn("not justified", self.accept("finish", code=1).stdout)

    def test_the_brief_leaves_out_the_authors_account(self):
        self.ready()
        text = self.accept("brief", "full", code=0).stdout
        for name in ("progress.md", "decisions.md", "narrative.json", "REPORT.md"):
            self.assertNotIn(name, text)
        self.assertIn("requirements.md", text)
        self.judge()
        self.assertIn("seconds", json.loads((self.home / "reviews/full.json").read_text())[-1])


class TestEvidence(AcceptCase):
    def setUp(self):
        super().setUp()
        self.png = self.root / "shot.png"
        self.png.write_bytes(b"\x89PNG\r\n\x1a\nxx")

    def ready(self):
        self.start([command(), {"type": "evidence", "proves": "the list scrolls", "fails_if": "it jumps"}])
        self.work()
        self.accept("run", code=3)

    def test_nothing_attached_is_not_proved(self):
        self.ready()
        self.accepted()
        self.assertIn("nothing is attached", self.accept("finish", code=1).stdout)
        self.accept("attach", "AC-1.2", str(self.png), "--note", "the list", code=0)
        self.accept("report", code=0)
        self.accept("finish", code=3)
        self.work("echo fine; echo again\n")
        self.accept("run", code=3)
        self.accepted()
        self.accept("finish", code=1)                       # it belonged to the older code

    def test_what_attach_refuses(self):
        self.ready()
        for name, data in (("a.svg", b"<svg/>"), ("fake.png", b"text"), (".env.txt", b"A=1"), ("x.sh", b"")):
            (self.root / name).write_bytes(data)
            self.accept("attach", "AC-1.2", str(self.root / name), "--note", "n", code=4)
        self.accept("attach", "AC-1.1", str(self.png), "--note", "n", code=4)
        link = self.root / "ok.txt"
        link.symlink_to(self.root / ".env.txt")
        self.accept("attach", "AC-1.2", str(link), "--note", "n", code=4)


class TestBlockedReport(AcceptCase):
    def blocked(self):
        self.accept("report", "--blocked", "the server is gone", "--tried", "restarted it", "--question", "Which one now?", code=0)
        text = self.report()
        for part in ("the server is gone", "restarted it", "Which one now?"):
            self.assertIn(part, text)
        return text

    def test_at_every_stage(self):
        self.blocked()                                      # nothing exists yet
        self.start(command(), freeze=False)
        self.assertIn("criterion 1", self.blocked())
        self.accept("freeze", code=0)
        self.put(".claude/tasks/demo/STATE.md", "# S\n\n- Status: in progress\n")
        self.commit("plan")
        self.put("app.sh", "echo half\n")
        self.assertIn("app.sh", self.blocked())
        self.assertIn("- Status: blocked", (self.task / "STATE.md").read_text())
        self.commit("half")
        self.accept("run")
        self.assertIn("Last failure", self.blocked())
        self.accept("finish", "--check", code=2)


class TestMilestones(AcceptCase):
    def test_a_milestone_runs_what_is_due(self):
        self.put(".claude/tasks/demo/mission.json", json.dumps({"milestones": [{"id": "M1"}, {"id": "M2"}, {"id": "M3"}]}))
        self.start(command(milestone="M1"), command("./app.sh; exit 1", milestone="M2"), {"type": "pending", "milestone": "M3"}, flow="mission")
        self.work()
        self.accept("run", "--milestone", "M1", code=0)
        self.assertEqual([c["label"] for c in self.last()["checks"]], ["AC-1.1"])
        self.accept("run", "--milestone", "M2", code=1)
        self.accept("run", "--milestone", "M9", code=4)
        self.assertIn("never filled in", self.accept("run", code=1).stdout)

    def test_a_mission_needs_the_runners_own_run(self):
        self.put(".claude/tasks/demo/mission.json", json.dumps({"milestones": [{"id": "M1"}]}))
        self.start(command(milestone="M1"), flow="mission")
        self.work()
        self.accept("run", code=0)
        self.accepted("final")
        self.assertIn("run --confirm", self.accept("finish", code=1).stdout)
        self.accept("run", "--confirm", code=0)
        self.accept("report", code=0)
        self.accept("finish", code=0)


if __name__ == "__main__":
    unittest.main()
