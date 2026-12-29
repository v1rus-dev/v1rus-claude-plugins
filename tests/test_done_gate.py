"""The gate on "done" (accept-guard.py -> v1rus-look): completion reports piped in as hook events, real repositories."""

import json
import os
import subprocess
import sys
import time
import unittest

from tests.test_accept import AcceptCase
from tests.test_look import GUARD, LOOK, OK, code
from tests.test_request_words import PREAMBLE, user

SEND = "orca-ide orchestration send --from x --type worker_done --subject 'Готово' --body %s --task-id t --dispatch-id d --outcome succeeded"
DONE = SEND % "'Всё сделано.'"
OPENLY = SEND % "'Всё сделано. Независимой проверки не было: агент не запустился.'"
BAD = {"verdict": "problems", "checked": ["app.sh:3"], "problems": [{"what": "prints twice", "how": "`./app.sh`"}]}


class TestDoneGate(AcceptCase):
    def setUp(self):
        super().setUp()
        self.log()
        self.hook("SessionStart")

    def log(self, *rows):
        self.put("log.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), base=self.root)

    def event(self, name, cwd=None, **kw):
        return json.dumps(dict({"hook_event_name": name, "cwd": str(cwd or self.proj), "session_id": "s", "transcript_path": str(self.root / "log.jsonl")}, **kw))

    def hook(self, name, **kw):
        r = subprocess.run([sys.executable, str(LOOK), "hook"], capture_output=True, text=True, env=self.env, timeout=60, input=self.event(name, **kw))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout

    def send(self, command=DONE, cwd=None, **env):
        """Why the report is refused, or None."""
        r = subprocess.run([sys.executable, str(GUARD)], capture_output=True, text=True, env=dict(self.env, **env), timeout=60,
                           input=self.event("PreToolUse", cwd=cwd, tool_name="Bash", tool_input={"command": command}))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        if not r.stdout.strip():
            return None
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        return out["permissionDecisionReason"]

    def looked(self, data=OK, project=None):
        for args, text in ((["brief"], None), (["record"], json.dumps(data))):
            r = subprocess.run([sys.executable, str(LOOK), "--project", str(project or self.proj), "--session", "s"] + args, capture_output=True,
                               text=True, env=self.env, input=text, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_medium_without_a_look_is_refused_and_with_one_passes(self):
        self.put("app.sh", code(30))
        self.assertIn("v1rus-core:acceptor", self.send())
        self.assertIsNotNone(self.send())                        # not only once, unlike the reminder at Stop
        self.looked()
        self.assertIsNone(self.send())

    def test_committed_work_is_measured_too(self):
        self.put("app.sh", code(30))
        self.commit("mine")
        self.assertIsNotNone(self.send())

    def test_a_later_change_makes_the_look_stale(self):
        self.put("app.sh", code(30))
        self.looked()
        self.put("app.sh", code(80))
        self.assertIn("80 changed", self.send().replace("81 changed", "80 changed"))

    def test_a_small_fix_after_the_look_does_not(self):
        self.put("app.sh", code(30))
        self.looked(BAD)
        self.put("app.sh", code(35))
        self.assertIsNone(self.send())

    def test_saying_it_openly_passes(self):
        for n, cmd in enumerate((OPENLY, "cat > r.txt <<'E'\nГотово.\nНезависимая проверка: не проводилась, мало времени\nE\n" + SEND.replace("--body %s", "--body-file r.txt"),
                                 SEND % '"$(cat $F)"', SEND.replace("--body %s", "--body-file ~/r.txt"), SEND % "'Done. Not independently checked: no agent.'")):
            self.put("r.txt", "Независимой проверки не было.", base=self.root)
            self.put("app.sh", code(40 * (n + 1)))
            self.assertIsNotNone(self.send(), n)
            self.assertIsNone(self.send(("F=%s/r.txt; " % self.root if "$F" in cmd else "") + cmd, HOME=str(self.root)), n)

    def test_other_words_about_the_check_do_not_pass(self):
        self.put("app.sh", code(30))
        for said in ("Независимая проверка пройдена.", "Независимая проверка не нашла проблем.", "Независимая проверка: нет замечаний.", "Независимая проверка: не было замечаний.",
                     "Независимая проверка не провалилась, всё чисто.", "Без независимой проверки не сдавал, она пройдена.", "No independent review findings remain.", "Ревьюер проверил, замечаний нет."):
            self.assertIsNotNone(self.send(SEND % ("'%s'" % said)), said)

    def test_the_ways_to_say_it(self):
        self.put("app.sh", code(30))
        for said in ("Независимой проверки не было после последних правок.", "Независимая проверка: нет", "Независимая проверка не была проведена: нет агента.",
                     "Независимая проверка не была выполнена", "Независимой проверки ещё не было.", "Сделано без независимой проверки.", "No independent check was made: no agent."):
            self.assertIsNone(self.send(SEND % ("'%s'" % said)), said)
            self.put("app.sh", (self.proj / "app.sh").read_text() + code(40, said[:3]))

    def test_open_problems_are_named(self):
        self.put("app.sh", code(30))
        self.looked(BAD)
        self.assertIn("problems found", self.send())
        self.assertIsNotNone(self.send(OPENLY))                  # it was checked: that is not what is open
        self.assertIsNone(self.send(SEND % "'Независимая проверка: остались проблемы, печатает дважды.'"))

    def test_the_reminder_at_stop_does_not_wash_it_off(self):
        for n in (30, 80):
            self.put("app.sh", code(n))
            self.looked(BAD)
        self.hook("Stop")                                        # never a third look: the reminder lets go, the report still has to say it
        self.assertIn("still open", self.send())

    def test_small_changes_and_no_changes_pass(self):
        self.assertIsNone(self.send())
        self.put("app.sh", code(8))
        self.put("README.md", code(300))
        self.assertIsNone(self.send())

    def test_only_a_real_report_counts(self):
        self.put("app.sh", code(30))
        for cmd in ("grep -rn 'orca-ide orchestration send --type worker_done' .", "echo \"%s\"" % DONE, "git commit -m 'refuse worker_done'",
                    "cat > note.md <<'E'\n%s\nE" % DONE, "# %s" % DONE, "orca-ide orchestration send --help --type worker_done",
                    "orca-ide orchestration send --type status --body 'worker_done comes later'", DONE.replace("succeeded", "failed")):
            self.assertIsNone(self.send(cmd), cmd)
        for cmd in ("ME=x; cd /tmp && " + DONE + " | tail -2", "/usr/bin/orca orchestration send \\\n --type=worker_done --body 'x'", "bash -c \"%s\"" % DONE,
                    "orca-dev orchestration send --type worker_done --body x; rm r.txt", "bash <<'E'\n%s\nE" % DONE):
            self.assertIsNotNone(self.send(cmd), cmd)

    def test_a_second_assignment_in_the_same_session(self):
        self.put("app.sh", code(30))
        self.assertIsNone(self.send(OPENLY))
        self.assertEqual(self.hook("Stop"), "")
        self.put("app.sh", code(35))
        self.assertIsNone(self.send())                           # the first one is settled; this one is small
        self.put("app.sh", code(90))
        self.assertIsNotNone(self.send())
        self.looked()
        self.assertIsNone(self.send())

    def second_repository(self):
        """A session that starts in a folder over two repositories, as with a workspace of several projects."""
        other = self.root / "other"
        other.mkdir()
        self.git("init", "-q", cwd=other)
        for k, v in (("user.email", "t@example.com"), ("user.name", "t")):
            self.git("config", k, v, cwd=other)
        self.put("a.sh", "echo a\n", base=other)
        self.put("old.sh", code(100), base=other)
        self.git("add", "a.sh", cwd=other)
        self.git("commit", "-qm", "a", cwd=other)
        os.utime(other / "old.sh", (time.time() - 9000, time.time() - 9000))      # unfinished work from before the session
        log = other / ".git/logs/HEAD"
        log.write_text("".join(row.partition("> ")[0] + "> %d +0000\t" % (time.time() - 9000) + row.partition("\t")[2] for row in log.read_text().splitlines(True)))
        at = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - 3600))
        self.log(user(PREAMBLE + "Do it", timestamp=at, cwd=str(self.root)), {"type": "assistant", "cwd": str(self.root), "message": {"content": [
            {"type": "tool_use", "name": "Write", "input": {"file_path": str(other / "a.sh")}}]}})
        return other

    def test_a_report_from_the_parent_folder_does_not_hide_the_repositories(self):
        other = self.second_repository()
        self.assertIsNone(self.send(cwd=self.root))
        self.assertIn("old.sh", self.git("status", "--short", cwd=other))          # still there, and it did not count

    def test_work_in_a_repository_the_session_did_not_start_in(self):
        other = self.second_repository()
        self.put("a.sh", code(30), base=other)
        self.git("commit", "-qam", "mine", cwd=other)
        said = self.send(cwd=self.root)
        self.assertIn(str(other), said)
        self.assertNotIn(str(self.proj) + ":", said)
        self.assertIn("31 changed lines in 1 files", said)       # without what was there before the assignment
        self.looked(project=other)
        self.assertIsNone(self.send(cwd=self.root))

    def test_pipelines_missions_and_the_switches(self):
        self.put("app.sh", code(30))
        self.assertIsNone(self.send(V1RUS_MISSION="m"))
        self.assertIsNone(self.send(V1RUS_DONE_GATE="0"))
        for off in ("done_gate", "look"):
            self.put(".claude/acceptance.config.json", '{"%s": false}' % off)
            self.assertIsNone(self.send())
        self.put(".claude/acceptance.config.json", '{"done_gate": false}')
        self.assertIn("medium", self.hook("Stop"))               # the reminder at Stop has its own switch
        self.put(".claude/acceptance.config.json", "{}")
        self.assertIsNotNone(self.send())
        self.put(".claude/tasks/demo/STATE.md", "- Branch: feature/demo\n")
        self.assertIsNone(self.send())


if __name__ == "__main__":
    unittest.main()
