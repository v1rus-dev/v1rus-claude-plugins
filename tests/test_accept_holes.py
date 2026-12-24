"""Ways to pass acceptance without earning it, or to be stopped for no reason, that an independent review found by running them."""

import importlib.machinery
import importlib.util
import json
import os
import struct
import unittest
import zlib

from tests.test_accept import ACCEPT, AcceptCase, command, scenario, write_junit


class TestHoles(AcceptCase):
    def ready(self, *checks, **kw):
        self.start(*(checks or (command(),)), **kw)
        self.work()

    def finished(self):
        self.accept("run", code=0)
        self.accepted()
        self.accept("finish", code=0)

    # what must not pass

    def test_a_new_defect_that_the_base_shares_can_be_lowered(self):
        self.start(command())
        self.put("export.sh", "echo wrong total; exit 1\n", 0o755)
        self.work()
        self.accept("run", code=0)
        self.search(scenario("N-1", "cat export.sh 2>&1 | grep 'right total'", "right total"))
        self.search(kind="explore")
        self.accept("run", "--nearby", code=0)              # without the new file it fails as well: looks like an old problem
        self.judge(nearby=[{"id": "N-1", "verdict": "not_proved", "evidence": "export.sh:1", "reason": "the feature is new"}])
        self.accept("report", code=0)
        self.accept("finish", code=1)

    def test_work_committed_before_the_contract_shows(self):
        self.put("tests/test_a.py", "def test_a():\n    assert f()\n    assert g()\n")
        self.commit("tests")
        self.git("branch", "-f", "main", "HEAD")
        self.put("tests/test_a.py", "def test_a():\n    pass\n")
        self.work()
        self.start(command(), fork=False, freeze=False)
        self.review()
        self.assertIn("--late", self.accept("freeze", code=4).stderr)
        self.accept("freeze", "--late", "it grew", code=0)
        self.commit("plan")
        self.accept("run", code=0)
        self.assertIn("tests/test_a.py", self.accept("brief", "full", code=0).stdout)

    def test_a_weakened_assertion_is_listed(self):
        self.put("tests/test_a.py", "def test_a():\n    assert f() == 1\n")
        self.commit("tests")
        self.start(command())
        self.put("tests/test_a.py", "def test_a():\n    assert True\n")
        self.work()
        self.accept("run", code=0)
        found = json.loads(self.accept("brief", "full", code=0).stdout)["test_changes"]
        self.assertEqual([t["path"] for t in found], ["tests/test_a.py"])

    def test_a_space_does_not_wash_off_a_flaky_check(self):
        flag = self.root / "flag"
        self.ready(command("test -e %s && ./app.sh" % flag))
        self.accept("run", code=1)
        flag.write_text("")
        c = self.contract()
        c["version"] = 2
        c["criteria"][0]["checks"][0]["run"] += " "
        c["amendments"].append({"version": 2, "criterion": "AC-1", "reason": "stable now"})
        self.save(c)
        self.commit("amend")
        self.assertIn("flaky", self.accept("run", code=1).stdout)

    def test_a_flaky_scenario_is_not_a_pass(self):
        flag = self.root / "flag"
        self.ready()
        self.accept("run", code=0)
        self.search(scenario("N-1", "if [ -e %s ]; then ./app.sh; else grep -q fine app.sh && touch %s; exit 1; fi" % (flag, flag)))
        self.search(kind="explore")
        self.accept("run", "--nearby")
        flag.write_text("")
        self.assertIn("flaky", self.accept("run", "--nearby").stdout)

    def test_an_easier_criterion_needs_a_new_acceptance(self):
        self.ready()
        self.finished()
        p = self.task / "requirements.md"
        p.write_text(p.read_text().replace("criterion 1", "something far easier"))
        self.commit("easier")
        self.assertNotEqual(self.accept("finish", "--check").returncode, 0)

    def test_uncommitted_help_is_refused(self):
        self.ready()
        self.put(".claude/tasks/demo/env.sh", "export WORD=fine\n")
        self.assertIn("env.sh", self.accept("run", code=4).stderr)
        self.commit("env")
        self.accept("run", code=0)
        c = self.contract()
        c["criteria"][0]["checks"][0]["proves"] = "less"
        self.save(c)
        self.assertIn("not committed", self.accept("run", code=4).stderr)
        self.commit("silently")
        self.assertIn("version", self.accept("run", code=4).stderr)

    def test_a_manual_look_elsewhere_does_not_replace_the_regression_test(self):
        look = {"type": "manual", "ask": "Look", "why": "eyes"}
        self.start(command(), look, kind="bugfix", freeze=False)
        self.assertIn("red", self.accept("freeze", code=4).stderr)

    def test_a_pending_check_fails_its_own_milestone(self):
        self.put(".claude/tasks/demo/mission.json", json.dumps({"milestones": [{"id": "M1"}, {"id": "M2"}]}))
        self.ready({"type": "pending", "milestone": "M1"}, command(milestone="M2"), flow="mission")
        self.assertNotEqual(self.accept("run", "--milestone", "M1").returncode, 0)

    def test_a_misplaced_field_is_refused_and_not_ignored(self):
        self.start(command(disposible=["a.sh"]), freeze=False)
        self.assertIn("unknown field disposible", self.accept("freeze", code=4).stderr)
        self.save(dict(self.contract(), criteria=[{"id": "AC-1", "checks": [command()]}]))
        self.accept("freeze", code=0)
        self.commit("plan")
        self.work()
        self.accept("run", code=0)
        self.assertIn("belongs inside `check`", self.search(scenario("N-1", disposable=["a.sh"]), code=4).stderr)

    # what must not be stopped

    def test_cleaning_rules_do_not_touch_the_acceptance(self):
        self.ready()
        self.finished()
        self.put(".claude/acceptance.config.json", json.dumps({"storage": {"rebuildable": ["build"]}}))
        self.commit("docs: report")
        self.accept("finish", "--check", code=0)
        self.put(".claude/acceptance.config.json", json.dumps({"storage": {"rebuildable": ["build"]}, "setup": "true"}))
        self.commit("another setup")
        self.assertNotEqual(self.accept("finish", "--check").returncode, 0)

    def test_a_missing_program_is_an_error_and_not_a_first_failure(self):
        self.ready(command("mytool && ./app.sh"))
        self.accept("run", code=2)
        self.put("bin/mytool", "#!/bin/sh\n", 0o755, base=self.root)
        self.env["PATH"] = "%s:%s" % (self.root / "bin", self.env["PATH"])
        self.accept("run", code=0)

    def test_the_developers_own_files_stop_nothing(self):
        self.put("notes.txt", "mine\n")
        self.put("README", "a\n")
        self.git("add", "README")
        self.git("commit", "-qm", "readme")
        self.put("README", "unfinished\n")
        self.put(".claude/tasks/demo/requirements.md", "- **AC-1** — x\n")
        self.git("branch", "-f", "main", "HEAD")
        self.accept("init", code=0)
        c = self.contract()
        c["criteria"][0]["checks"] = [command()]
        self.save(c)
        self.accept("freeze", code=0)
        self.put("app.sh", "echo fine\n", 0o755)
        self.git("add", ".claude", "app.sh")
        self.git("commit", "-qm", "feat")
        self.accept("run", code=0)
        self.put("README", "changed by the task and forgotten\n")
        self.assertIn("README", self.accept("run", code=4).stderr)

    def test_the_failing_line_itself_may_be_the_match(self):
        line = "AssertionError: assert total([1]) == 1.0 (got 2)"
        self.start(command("sh check.sh", red={"mode": "base", "overlay": ["check.sh"], "match": line}), kind="bugfix")
        self.put("check.sh", "if grep -q broken app.sh; then echo '%s'; exit 1; fi; echo fine\n" % line)
        self.work()
        self.accept("run", code=0)

    def test_output_with_a_copied_value_is_compared_as_it_is(self):
        self.put(".gitignore", "out/\n.env\n")
        self.put(".claude/acceptance.config.json", json.dumps({"copy": [".env"]}))
        self.commit("cfg")
        self.put(".env", "APP_NAME=my-product\n")
        self.start(command(output="my-product started"))
        self.accept("approve", code=0)
        self.work("echo my-product started\n")
        self.accept("run", code=0)

    def test_an_answer_after_later_work_keeps_the_report(self):
        self.start([command(), {"type": "manual", "ask": "Look", "why": "eyes"}])
        self.work()
        self.accept("run")
        self.accepted()
        self.accept("finish", code=3)
        self.put("other.txt", "x")
        self.commit("other work")
        self.accept("answer", "AC-1.2", "ok", "--note", "fine", code=0)
        self.assertTrue((self.home / "finish.json").exists())

    def test_the_users_worktrees_and_files_survive(self):
        self.git("worktree", "add", "-q", str(self.root / "wt"), "-b", "other")
        os.rename(self.root / "wt", self.root / "unmounted")
        self.put(".gitignore", "out/\nlocal/\n")
        self.put("res/strings.xml", "<r/>\n")
        self.put(".claude/acceptance.config.json", json.dumps({"workspace": "in-place"}))
        self.commit("cfg")
        self.put("local/mine.xml", "<mine/>\n")
        self.put("keep.xml", "<testsuite/>", base=self.root / "ext")
        os.symlink(self.root / "ext", self.proj / "local/link")
        self.start(command(write_junit(), expect={"tests": {"report": "**/*.xml", "min": 1}}))
        self.work()
        self.accept("run", code=0)
        os.rename(self.root / "unmounted", self.root / "wt")
        self.git("status", cwd=self.root / "wt")
        for path in (self.proj / "res/strings.xml", self.proj / "local/mine.xml", self.root / "ext/keep.xml"):
            self.assertTrue(path.exists(), path)

    def test_a_resumed_task_is_no_longer_blocked(self):
        self.put(".claude/tasks/demo/STATE.md", "# S\n\n- Status: in progress\n- Branch: feature/demo\n")
        self.start(command())
        self.accept("report", "--blocked", "no device")
        self.assertIn("Status: blocked", (self.task / "STATE.md").read_text())
        self.commit("blocked")
        self.work()
        self.accept("run", code=0)
        self.assertIn("Status: in progress", (self.task / "STATE.md").read_text())



class TestAttacks(AcceptCase):
    """What three attacking agents got through, or lost, in the acceptance."""

    def ready(self, *checks, **kw):
        self.start(*(checks or (command(),)), **kw)
        self.work()

    def test_an_answer_to_a_look_does_not_clear_a_refused_criterion(self):
        self.ready([command(), {"type": "manual", "ask": "Look at it", "why": "taste"}])
        self.accept("run")
        self.search()
        self.search(kind="explore")
        self.judge(AC_1={"verdict": "broken", "reason": "the total is wrong"}, code=0)
        self.accept("answer", "AC-1.2", "ok", "--note", "looks fine", code=1)
        self.assertNotEqual(self.accept("finish").returncode, 0)
        self.accept("answer", "AC-1", "accept-risk", "--note", "known, fixed next week", code=3)
        self.accept("report", code=0)
        self.accept("finish", code=3)
        self.assertIn("known, fixed next week", self.report())

    def test_the_text_of_a_criterion_is_part_of_the_version(self):
        self.ready()
        self.put(".claude/tasks/demo/requirements.md", "# Demo task\n\n- **AC-1** — it starts\n")
        self.commit("easier")
        self.assertIn("the text of a criterion changed", self.accept("run", code=4).stderr)

    def test_the_starting_point_stays(self):
        self.start(command(), freeze=False)
        self.commit("work before the freeze")
        c = self.contract()
        c["base"] = self.git("rev-parse", "HEAD")
        self.save(c)
        self.assertIn("is not the commit `init` wrote", self.accept("freeze", code=4).stderr)

    def test_a_command_that_cannot_fail_or_reads_the_records(self):
        for run in ("./app.sh; echo fine", "cd %s && ./app.sh" % self.proj, "bash .claude/tasks/demo/check.sh"):
            with self.subTest(run):
                self.start(command(run), freeze=False)
                self.accept("freeze", code=4)
                self.git("clean", "-qfdx", ".claude")
        self.start(command("rm -f x || true; ./app.sh"), freeze=False)
        self.accept("freeze", code=0)

    def test_a_check_that_failed_once_on_this_code_stays_flaky(self):
        flag = self.root / "flag"
        self.ready(command("test ! -e %s && ./app.sh" % flag))
        self.accept("run", code=0)
        flag.write_text("")
        self.accept("run")
        flag.unlink()
        self.search()
        self.search(kind="explore")
        self.judge()
        self.assertNotEqual(self.accept("finish").returncode, 0)

    def test_an_earlier_refusal_is_in_the_report(self):
        self.ready()
        self.accept("run", code=0)
        self.search()
        self.search(kind="explore")
        self.judge(AC_1={"verdict": "not_proved", "reason": "only the start was tried"})
        self.accepted()
        self.assertIn("only the start was tried", self.report())

    def test_a_small_fix_keeps_the_search_and_runs_its_scenarios_again(self):
        self.ready()
        self.accept("run", code=0)
        self.search(scenario("N-1", "./app.sh | grep -c twice", "1"))
        self.search(kind="explore")
        self.accept("run", "--nearby")
        self.judge(nearby=[{"id": "N-1", "verdict": "confirmed", "evidence": "ran `./app.sh`"}])
        self.assertNotEqual(self.accept("finish").returncode, 0)
        self.work("echo fine\necho twice\n")
        self.assertIn("no new search is needed", self.accept("brief", "explore", code=4).stderr)
        self.assertIn("not finished", self.accept("finish").stdout + self.accept("finish").stderr)      # nothing ran on the new code yet
        self.accept("run", code=0)
        self.accept("run", "--nearby", code=0)
        self.judge(nearby=[{"id": "N-1", "verdict": "confirmed", "evidence": "ran `./app.sh`"}])
        self.accept("report", code=0)
        self.accept("finish", code=0)
        self.assertIn("nobody searched anew", self.report())

    def test_more_than_a_small_fix_needs_a_new_search(self):
        self.ready()
        self.search()
        self.put("more.sh", "echo x\n" * 40)
        self.commit("much more")
        self.accept("brief", "nearby", code=0)
        self.accept("run", code=0)
        self.assertIn("search for what else could have broken", self.accept("finish").stdout)

    def test_another_criterion_needs_a_new_search(self):
        self.ready()
        self.search()
        self.put(".claude/tasks/demo/requirements.md", "# Demo task\n\n- **AC-1** — something new\n")
        c = self.contract()
        c["version"] = 2
        c["amendments"].append({"version": 2, "criterion": "AC-1", "reason": "reworded"})
        self.save(c)
        self.commit("amend")
        self.accept("brief", "nearby", code=0)

    def test_a_task_folder_that_is_a_link_is_refused(self):
        away = self.root / "away"
        away.mkdir()
        (self.proj / ".claude/tasks").mkdir(parents=True)
        os.symlink(away, self.proj / ".claude/tasks/demo")
        (away / "requirements.md").write_text("- **AC-1** — a\n")
        self.accept("init", "--kind", "feature", "--flow", "light", "--language", "en", code=4)
        self.assertEqual([p.name for p in away.iterdir()], ["requirements.md"])

    def test_an_empty_screen_is_not_a_picture(self):
        accept = load_accept()
        def png(rows):
            part = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
            return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 200, 200, 8, 2, 0, 0, 0))
                    + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))
        self.assertTrue(accept.plain(png((b"\0" + b"\xff\xff\xff" * 200) * 200)))
        self.assertFalse(accept.plain(png(b"".join(b"\0" + bytes((x * y) % 256 for x in range(600)) for y in range(200)))))

    def test_character_classes_in_globs(self):
        rx = load_accept().glob_rx("src/[ab]/*.[!c]s")
        self.assertTrue(rx.match("src/a/x.rs"))
        self.assertFalse(rx.match("src/c/x.rs"))
        self.assertFalse(rx.match("src/a/x.cs"))


def load_accept():
    loader = importlib.machinery.SourceFileLoader("v1rus_accept_mod", str(ACCEPT))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod

if __name__ == "__main__":
    unittest.main()
