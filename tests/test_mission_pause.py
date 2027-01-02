"""A pause freezes the runner with everything it started while the clock goes on (agents-load, a cgroup freezer, SIGSTOP):
the time of the pause counts towards no limit, and what the pause broke is no failed attempt."""

import json
import os
import signal
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from test_mission import RUNNER, MissionCase, step, vm

ACCEPT = RUNNER.parent / "v1rus-accept"
LOAD = ("import importlib.machinery as a, importlib.util as b, sys; l = a.SourceFileLoader('vm', %r); "
        "vm = b.module_from_spec(b.spec_from_loader('vm', l)); l.exec_module(vm); ")
PAUSE = 4                                         # seconds; longer than every limit here
LIMIT = 3 / 60                                    # minutes
# Broken by a pause as a test with a time limit of its own is: red when its second took longer. Leaves a line per run.
OWN_LIMIT = ("echo run >> %s; " + '"' + sys.executable + '"' +
             " -c 'import sys, time; t = time.time(); time.sleep(1.5); sys.exit(time.time() - t > 3)'")


def tree(pid):
    kids, out, todo = {}, [pid], [pid]
    for line in subprocess.run(["ps", "-A", "-o", "pid=", "-o", "ppid="], capture_output=True, text=True).stdout.splitlines():
        p, parent = map(int, line.split())
        kids.setdefault(parent, []).append(p)
    while todo:
        more = kids.get(todo.pop(), [])
        out += more
        todo += more
    return out


@unittest.skipIf(os.name == "nt", "signals of POSIX")
class TestPause(MissionCase):
    def start(self, code, **env):
        """A process with the runner loaded, where a stall of a second already counts as a pause."""
        return subprocess.Popen([sys.executable, "-c", LOAD % str(RUNNER) + "vm.PAUSE_SEEN = 1; " + code],
                                env=dict(os.environ, **env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def pause(self, proc, when):
        """Stop the process with all its children once `when` exists, for PAUSE seconds; -> its output."""
        end = time.time() + 30
        while not when.exists():
            self.assertLess(time.time(), end, "never started")
            time.sleep(0.02)
        time.sleep(0.3)
        pids = tree(proc.pid)
        for p in pids:
            os.kill(p, signal.SIGSTOP)
        time.sleep(PAUSE)
        for p in reversed(pids):
            os.kill(p, signal.SIGCONT)
        out = proc.communicate(timeout=60)[0]
        self.code = proc.returncode
        return out

    def real_run(self, actions):
        """The mission in real time, unlike run_mission: limits of a session count."""
        self.scenario.write_text(json.dumps(actions))
        env = {"V1RUS_MISSION_CLAUDE": "%s %s" % (sys.executable, self.fake), "FAKE_SCENARIO": str(self.scenario),
               "FAKE_ARGV_LOG": str(self.argv_log), "V1RUS_MISSION_NET_PROBE": "up", "V1RUS_MISSION_NO_NOTIFY": "1"}
        return self.start("sys.exit(vm.main(['run', 'demo', '--project', %r]))" % str(self.proj), **env)

    def mark(self, name):
        return self.proj.parent / name

    def test_a_paused_session_keeps_its_time_and_its_attempt(self):
        self.mission([step("S1")], budget={"session_timeout_min": LIMIT, "attempts_per_step": 1})
        seen = self.mark("seen")
        out = self.pause(self.real_run(["sh:done:touch %s; sleep 1.5; echo x > a; git add a; git commit -qm a" % seen, "done"]), seen)
        self.assertEqual(self.code, 0, out)
        self.assertNotIn("timeout", out)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "final"])
        self.assertEqual(self.state()["ms"]["M1"]["sessions"], 1)

    def test_a_session_broken_by_a_pause_goes_on(self):
        self.mission([step("S1")], budget={"attempts_per_step": 1})
        seen = self.mark("seen")
        out = self.pause(self.real_run(["sh::" + OWN_LIMIT % seen, "done", "done"]), seen)
        self.assertEqual(self.code, 0, out)
        calls = self.calls()
        self.assertEqual([c["step"] for c in calls], ["S1", "S1", "final"])
        first = calls[0]["argv"]
        self.assertEqual(calls[1]["argv"][calls[1]["argv"].index("--resume") + 1], first[first.index("--session-id") + 1])
        self.assertEqual(self.state()["ms"]["M1"]["sessions"], 1)

    def test_a_retry_of_a_paused_session_is_no_lost_attempt(self):
        self.mission([step("S1")], budget={"attempts_per_step": 1})
        seen = self.mark("seen")
        out = self.pause(self.real_run(["sh:retry,--note,the tests timed out:touch %s; sleep 1" % seen, "done", "done"]), seen)
        self.assertEqual(self.code, 0, out)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "S1", "final"])
        self.assertNotIn("excused", self.state())

    def test_a_check_broken_by_a_pause_runs_again(self):
        seen = self.mark("seen")
        self.mission([step("S1", check=OWN_LIMIT % seen)], budget={"step_check_min": LIMIT, "attempts_per_step": 1})
        out = self.pause(self.real_run(["done", "done"]), seen)
        self.assertEqual(self.code, 0, out)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "final"])
        self.assertEqual(len(seen.read_text().split()), 2, out)
        self.assertNotIn("late_check", self.data()["steps"][0])

    def test_a_push_broken_by_a_pause_runs_again(self):
        seen = self.mark("seen")
        self.mission([step("S1")])
        hook = self.proj / ".git" / "hooks" / "pre-push"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\n" + OWN_LIMIT % seen + "\n")
        hook.chmod(0o755)
        out = self.pause(self.real_run(["done", "done"]), seen)
        self.assertEqual(self.code, 0, out)
        self.assertNotIn("push failed", out)
        self.assertEqual(self.remote_head(), self.git("rev-parse", "HEAD"))

    def test_a_check_of_the_acceptance_broken_by_a_pause_runs_again(self):
        seen = self.mark("seen")
        code = ("vm.runner.PAUSE_SEEN = 1; vm.clean_text = lambda task, text, env: text; "
                "print(vm.shell(None, %r, %r, None, %r)[0])" % (OWN_LIMIT % seen, str(self.proj), LIMIT))
        proc = subprocess.Popen([sys.executable, "-c", LOAD % str(ACCEPT) + code], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        out = self.pause(proc, seen)
        self.assertEqual(out.split()[-1], "0", out)
        self.assertEqual(len(seen.read_text().split()), 2)

    def test_a_picture_broken_by_a_pause_is_taken_again(self):
        seen = self.mark("seen")
        code = ("vm.runner.PAUSE_SEEN = 1; task = type('T', (), {'project': %r, 'slug': 'demo'}); "
                "vm.picture_problem = lambda data: None; vm.store = lambda task, data, ext: 'kept'; "
                "print(vm.capture_by_adapter(task, %r, {'screen': 'Home'}, 'default', 'after', %r, %r))" % (
                    str(self.proj), "f() { " + OWN_LIMIT % seen + """ && "$0" -c 'import json, sys; open(json.load(sys.stdin)["out"], "w").close()'; }; f""",
                    str(self.proj), LIMIT))
        code = code.replace('"$0" -c', sys.executable + " -c")
        proc = subprocess.Popen([sys.executable, "-c", LOAD % str(ACCEPT) + code], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        self.assertIn("('kept', None)", self.pause(proc, seen))

    def test_a_stop_during_a_pause_does_not_run_the_check_again(self):
        seen = self.mark("seen")
        self.mission([step("S1", check=OWN_LIMIT % seen)], budget={"attempts_per_step": 1})
        proc = self.real_run(["done", "done"])
        stop = self.proj / ".claude/tasks/demo/runtime/stop.request"
        threading.Thread(target=lambda: (time.sleep(.1), [time.sleep(.05) for _ in iter(seen.exists, True)], stop.touch())).start()
        out = self.pause(proc, seen)
        self.assertEqual(self.state()["status"], "stopped", out)
        self.assertEqual(len(seen.read_text().split()), 1, out)
        self.assertEqual(self.data()["steps"][0].get("attempts", 0), 0)

    def test_a_retry_of_a_paused_final_session_is_no_lost_attempt(self):
        self.mission([step("S1")], budget={"attempts_per_step": 1})
        seen = self.mark("seen")
        out = self.pause(self.real_run(["done", "sh:retry:touch %s; sleep 1" % seen, "done"]), seen)
        self.assertEqual(self.code, 0, out)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "final", "final"])

    def test_what_lasts_is_measured_without_the_pause(self):
        now = [1000.0]
        with mock.patch.object(vm, "PAUSED", [0.0]), mock.patch.dict(os.environ):
            os.environ.pop("V1RUS_MISSION_FAKE_TIME", None)
            with mock.patch.object(vm.time, "time", lambda: now[0]), \
                    mock.patch.object(vm.time, "sleep", lambda s: now.__setitem__(0, now[0] + 7200 + s)):
                clock = vm.Clock()
                start = clock.awake()
                clock.sleep(1)
                self.assertEqual(clock.now() - 1000, 7201)
                self.assertEqual(clock.awake() - start, 1)

    def test_a_hang_without_a_pause_still_times_out(self):
        self.mission([step("S1")], budget={"session_timeout_min": 1 / 60, "attempts_per_step": 2})
        proc = self.real_run(["sleep", "sleep"])
        out = proc.communicate(timeout=60)[0]
        self.assertEqual(proc.returncode, 3, out)
        self.assertEqual(out.count("timeout after"), 2, out)
        self.assertEqual(self.data()["steps"][0]["status"], "blocked")
        start = time.time()
        self.assertIsNone(vm.execute(vm.Mission(str(self.proj), "demo"), "sleep 30", 1.5 / 60)[0])
        self.assertLess(time.time() - start, 10)


del MissionCase                                   # imported for its helpers: its tests run in their own module

if __name__ == "__main__":
    unittest.main()
