"""The gate on "done" (accept-guard.py -> v1rus-look): completion reports piped in as hook events, real repositories."""

import json
import os
import subprocess
import sys
import time
import unittest

from tests.test_accept import AcceptCase, command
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

    def send(self, command=DONE, cwd=None, session_id="s", **env):
        """Why the report is refused, or None."""
        r = subprocess.run([sys.executable, str(GUARD)], capture_output=True, text=True, env=dict(self.env, **env), timeout=60,
                           input=self.event("PreToolUse", cwd=cwd, session_id=session_id, tool_name="Bash", tool_input={"command": command}))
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
                     "Независимая проверка не провалилась, всё чисто.", "Без независимой проверки не сдавал, она пройдена.", "No independent review findings remain.", "Независимый просмотр кода не нашёл замечаний.", "Ревью: нет замечаний.", "Ревью не нашло ошибок.",
                     "Не сделано из взятого: ничего. Независимая проверка пройдена.", "Проверка не нашла замечаний.", "Никто не пожаловался.", "Замечания проверки исправлены.",
                     "Без ревью не сдавал.", "Не проверено:\n- стенд\n- независимая проверка пройдена, замечаний нет\n", "Independent review was not negative.", "Код проверен, ошибок нет.", "Ревьюер проверил, замечаний нет."):
            self.assertIsNotNone(self.send(SEND % ("'%s'" % said)), said)

    def test_the_ways_to_say_it(self):
        self.put("app.sh", code(30))
        for said in ("Независимой проверки не было после последних правок.", "Независимая проверка: нет", "Независимая проверка не была проведена: нет агента.",
                     "Независимая проверка не была выполнена", "Независимой проверки ещё не было.", "Сделано без независимой проверки.", "No independent check was made: no agent.",
                     "Независимого просмотра кода не было: задание велело работать одному.", "стенд не проверен, независимого просмотра кода не было.",
                     "Ревью не проводилось.", "Ревью кода не было, времени нет.", "Код никто, кроме меня, не смотрел.", "Без ревью: подагенты запрещены.",
                     "Не делал независимую проверку: задание запретило.", "Приёмщика не запускал, независимой приёмки не было.",
                     "Замечания последней проверки внесены, но повторно не проверялись.",
                     "Not done: the independent review (you said no subagents), and a run on a stand.", "Nobody else reviewed the code.",
                     "## Не проверено\n- Настоящие модели.\n- Clippy и независимая проверка: они на общем коммите.\n", "Merged without code review."):
            self.assertIsNone(self.send(SEND % ("'%s'" % said)), said)
            self.put("app.sh", (self.proj / "app.sh").read_text() + code(40, "w%d" % len((self.proj / "app.sh").read_text())))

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
        self.put("send.sh", "#!/bin/bash\n%s\n" % DONE, base=self.root)
        self.assertIsNone(self.send("cat %s/send.sh" % self.root))
        for cmd in ("ME=x; cd /tmp && " + DONE + " | tail -2", "/usr/bin/orca orchestration send \\\n --type=worker_done --body 'x'", "bash -c \"%s\"" % DONE,
                    "orca-dev orchestration send --type worker_done --body x; rm r.txt", "bash <<'E'\n%s\nE" % DONE, "cat > /tmp/no/x.sh <<'E'\n%s\nE\nbash /tmp/no/x.sh 2>&1 | tail -3" % DONE, "bash %s/send.sh" % self.root,
                    "cd /tmp && %s/send.sh" % self.root):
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
        self.assertIsNotNone(self.send())                        # notes about the work are not a pipeline
        self.put(".claude/tasks/demo/mission.json", "{}")
        self.assertIsNone(self.send())                           # a mission has its runner

    def test_a_pipeline_task_passes_only_once_it_is_accepted(self):
        self.start(command())
        self.put(".claude/tasks/demo/STATE.md", "- Status: in progress\n- Branch: feature/demo\n")
        self.assertIsNone(self.send())                           # nothing is written yet
        self.put("app.sh", "".join("# %d\n" % i for i in range(40)) + "echo fine\n")
        self.commit("work")
        self.assertEqual(self.hook("Stop"), "")
        self.assertIn("v1rus-accept finish", self.send())        # and Stop has not washed it off
        self.review_by("reviewer", ["app.sh"])
        self.assertIsNotNone(self.send())                        # one step of a pipeline, not its acceptance
        self.assertIsNotNone(self.send(SEND % "'Готово. Приёмка пройдена.'"))
        for said in ("Приёмка не пройдена: нет устройства.", "Сделано, приёмки ещё не было.", "Независимой проверки не было."):
            self.assertIsNone(self.send(SEND % ("'%s'" % said)), said)
            self.put("app.sh", (self.proj / "app.sh").read_text() + code(40, said[:3]))
            self.commit("more")
        self.put("app.sh", "echo fine\n" + "# x\n" * 40)
        self.commit("last")
        self.accept("run", code=0)
        self.search()
        self.judge()
        self.accept("report", code=0)
        self.accept("finish", code=0)
        self.assertIsNone(self.send())

    def test_unfinished_work_may_be_reported_and_stays_unchecked(self):
        self.put("app.sh", code(30))
        self.assertIsNone(self.send(DONE.replace("'Готово'", "'Пауза: выгрузка, задание не закончено'")))
        self.assertIsNotNone(self.send())
        self.assertIsNotNone(self.send(SEND % ("'Готово всё. " + "Подробности. " * 30 + "Старая задача не закончена.'")))

    def review_by(self, kind, files, said="### Verdict: PASS", agent="a1", during=None, tool="Read", session="s", hook=True):
        """A reviewer of this session as the harness leaves it: the start through the hook, then its own log."""
        if hook:
            self.hook("SubagentStart", agent_id=agent, agent_type="v1rus-core:" + kind)
        if during:
            during()
        now = lambda n: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() + n))
        rows = [{"type": "assistant", "timestamp": now(0), "message": {"content": [
            {"type": "tool_use", "name": tool, "input": {"file_path" if tool == "Read" else "path": str(self.proj / f)}}]}} for f in files]
        rows += [{"type": "assistant", "timestamp": now(0), "message": {"content": [{"type": "text", "text": said}]}}]
        base = "log/subagents/agent-" + agent
        old = (self.root / (base + ".jsonl")).read_text() if (self.root / (base + ".jsonl")).exists() else ""
        self.put(base + ".jsonl", old + "".join(json.dumps(r) + "\n" for r in rows), base=self.root)
        self.put(base + ".meta.json", json.dumps({"agentType": "v1rus-core:" + kind}), base=self.root)

    def test_a_reviewer_that_read_the_code_counts(self):
        self.put("app.sh", code(30))
        self.review_by("reviewer", ["app.sh"])
        self.assertEqual(self.hook("Stop"), "")
        self.assertIsNone(self.send())
        self.put("app.sh", code(90))
        self.assertIsNotNone(self.send())                        # it does not fit the code any more

    def test_generated_files_are_not_the_change(self):
        self.put("api.ts", "// Code generated by x. DO NOT EDIT.\n" + code(300))
        self.assertIsNone(self.send())
        self.put("mine.ts", code(30) + "// do not edit\n")
        self.assertIn("31 changed", self.send().replace("32 changed", "31 changed"))

    def test_a_switch_before_the_work_is_not_the_work(self):
        self.git("checkout", "-qb", "side")
        self.put("app.sh", code(300))
        self.commit("someone else")
        self.git("checkout", "-q", "-")
        self.hook("SessionStart", session_id="s2")
        self.git("checkout", "-q", "side")
        self.put("app.sh", code(306))
        self.commit("mine")
        self.put("examples/try.sh", code(300))
        self.assertIsNone(self.send(session_id="s2"))
        self.put("app.sh", code(340))
        self.assertIn("34 changed", self.send(session_id="s2"))

    def test_a_big_change_allows_a_bigger_fix(self):
        self.put("app.sh", code(600))
        self.looked()
        self.put("app.sh", code(650))
        self.assertIsNone(self.send())
        self.put("b.sh", code(5000, "b"))
        self.looked()
        self.put("b.sh", code(5150, "b"))
        self.assertIsNotNone(self.send())

    def test_reviewers_of_parts_add_up(self):
        self.put("app.sh", code(30))
        self.review_by("reviewer", ["app.sh"])
        self.put("b.sh", code(40, "b"))
        self.assertIsNotNone(self.send())
        self.review_by("reviewer", ["b.sh"], agent="a2")
        self.assertIsNone(self.send())

    def test_findings_answered_in_another_repository(self):
        other = self.second_repository()
        self.put("a.sh", code(30), base=other)
        self.put("app.sh", code(30))
        self.review_by("reviewer", ["app.sh", str(other / "a.sh")], "WARN: 1 major")
        self.assertIn("still open", self.send())
        self.put("a.sh", code(33), base=other)
        self.assertIsNone(self.send())

    def test_a_reviewer_that_does_not_count(self):
        self.put("app.sh", code(30))
        self.put("README.md", "x\n")
        for n, (kind, files, kw) in enumerate((("expert-reviewer", ["app.sh"], {}), ("reviewer", [], {}), ("reviewer", ["README.md"], {}),
                                               ("reviewer", ["app.sh"], {"said": "You've hit your limit"}), ("reviewer", ["app.sh"], {"hook": False}),
                                               ("reviewer", ["app.sh"], {"during": lambda: self.put("app.sh", code(80))}))):
            self.review_by(kind, files, agent="b%d" % n, **kw)
            self.assertIsNotNone(self.send(), (kind, files, kw))

    def test_an_answer_from_before_a_restart_does_not_cover_the_new_code(self):
        self.put("app.sh", code(30))
        self.review_by("reviewer", ["app.sh"])
        self.put("app.sh", code(90))
        time.sleep(1.1)
        self.hook("SubagentStart", agent_id="a1", agent_type="v1rus-core:reviewer")
        self.assertIsNotNone(self.send())
        self.review_by("reviewer", ["app.sh"], hook=False)
        self.assertIsNone(self.send())

    def test_what_a_reviewer_found_is_fixed_or_named(self):
        self.put("app.sh", code(30))
        self.review_by("reviewer", ["app.sh"], "**WARN: 0 critical, 1 major**")
        self.assertIn("found problems", self.hook("Stop"))
        self.assertIn("still open", self.send())
        self.assertIsNone(self.send(SEND % "'Готово. Ревью: осталось одно замечание, печатает дважды.'"))
        self.put("app.sh", code(70))
        self.review_by("reviewer", ["app.sh"], "FAIL: печатает дважды", agent="a2")
        self.put("app.sh", code(75))
        self.assertIsNone(self.send())

    def test_an_acceptor_without_the_script_counts_too(self):
        self.put("app.sh", code(30))
        self.review_by("acceptor", ["app.sh"], "Mode `look`: verdict **ok**.")
        self.assertIsNone(self.send())

    def test_the_author_cannot_write_the_record(self):
        for cmd in ("echo '{}' | python3 /p/scripts/v1rus-look hook", "python3 '/p/v1rus-look' --session s hook < e.json", "echo x > .git/v1rus-look/s.a1.started",
                    "tee /r/.git/worktrees/w/v1rus-look/s.json < x"):
            self.assertIn("nly", self.send(cmd) or "", cmd)
        for cmd in ("python3 /p/v1rus-look --project . measure", "cat .git/v1rus-look/s.json", "git log -- hooks/v1rus-look"):
            self.assertIsNone(self.send(cmd), cmd)


if __name__ == "__main__":
    unittest.main()
