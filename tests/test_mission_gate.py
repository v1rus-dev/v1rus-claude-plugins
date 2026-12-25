"""Tests for the machine gate of plugins/v1rus-core/scripts/v1rus-mission: turns, memory, disk, kills."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from tests.test_mission import MissionCase, step, vm

GB = 1024 * 1024                                # in /proc/meminfo units


class GateCase(MissionCase):
    def setUp(self):
        super().setUp()
        base = Path(self.tmp.name)
        self.gate_dir, self.meminfo, self.limits = base / "gate", base / "meminfo", base / "limits.json"
        self.memory(20, 30)
        self.limits.write_text('{"missions": 2, "min_memory_mb": 4096, "min_disk_mb": 0}')
        patch = mock.patch.dict(os.environ, V1RUS_GATE_DIR=str(self.gate_dir), V1RUS_MEMINFO=str(self.meminfo),
                                V1RUS_LIMITS=str(self.limits), V1RUS_MISSION_FAKE_TIME="1765000000",
                                V1RUS_MISSION_NO_NOTIFY="1")
        patch.start()
        self.addCleanup(patch.stop)
        self.lines = []

    def memory(self, free, swap):
        self.meminfo.write_text("MemTotal: %d kB\nMemAvailable: %d kB\nSwapTotal: %d kB\nSwapFree: %d kB\n" % (
            32 * GB, free * GB, 32 * GB, swap * GB))

    def gate(self):
        self.mission([step("S1")])
        m = vm.Mission(str(self.proj), "demo")
        m.ensure_runtime()
        return vm.Gate(m, vm.Clock(), self.lines.append)

    def other(self, where="working", joined=0.0, **more):
        """Another live process takes a place in the gate."""
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.gate_dir.mkdir(exist_ok=True)
        path = self.gate_dir / "gate.json"
        st = json.loads(path.read_text()) if path.exists() else {"working": [], "waiting": [], "joined": joined}
        st[where].append({"pid": p.pid, "start": vm.process_id(p.pid), "slug": "other", **more})
        path.write_text(json.dumps(st))
        return p

    def saved(self):
        return json.loads((self.gate_dir / "gate.json").read_text())

    def step_now(self, gate, waited=0):
        return gate.update(lambda st: gate.step(st, waited))

    def test_a_free_computer_is_taken_at_once_and_left(self):
        g = self.gate()
        self.assertTrue(g.take())
        self.assertEqual([x["pid"] for x in self.saved()["working"]], [os.getpid()])
        self.assertEqual(self.lines, [])
        g.release()
        self.assertEqual(self.saved()["working"], [])

    def test_the_cap_holds_and_a_dead_mission_frees_its_place(self):
        g = self.gate()
        self.other()
        p = self.other()
        self.assertIn("the limit is 2", self.step_now(g))
        p.kill()
        p.wait()
        self.assertIsNone(self.step_now(g))

    def test_a_reused_pid_does_not_hold_a_place(self):
        g = self.gate()
        self.other()
        self.other()
        st = self.saved()
        st["working"][0]["start"] = "another"
        (self.gate_dir / "gate.json").write_text(json.dumps(st))
        self.assertIsNone(self.step_now(g))

    def test_who_waits_goes_before_who_works_on(self):
        g = self.gate()
        self.limits.write_text('{"missions": 1, "min_disk_mb": 0}')
        g.limits = vm.machine_limits()
        self.assertIsNone(self.step_now(g))
        self.assertIsNone(self.step_now(g))         # nobody waits: the turn goes on
        self.other("waiting")
        self.assertIn("other is next", self.step_now(g))
        self.assertEqual([x["slug"] for x in self.saved()["waiting"]], ["other", "demo"])

    def test_two_missions_do_not_start_in_the_same_minute(self):
        g = self.gate()
        self.other(joined=g.clock.now() - 5)
        self.assertIn("just started", self.step_now(g))
        g.clock.sleep(vm.GATE_SETTLE)
        self.assertIsNone(self.step_now(g))

    def test_low_memory_or_swap_waits_but_not_for_ever_when_alone(self):
        g = self.gate()
        for free, swap in ((2, 30), (6, 1)):
            self.memory(free, swap)
            self.assertIn("free", self.step_now(g))
        self.memory(20, 1)                          # full swap alone is no shortage
        self.assertIsNone(self.step_now(g))
        g.release()
        self.memory(2, 30)
        self.assertTrue(g.take())
        self.assertIn("waiting for the computer: 2.0 GB of memory free", self.lines[0])
        self.assertTrue(any("NOTIFY" in x for x in self.lines))
        self.assertIsNone(self.step_now(g))         # its patience ran out once: not an hour before every session
        self.other()
        self.assertIsNotNone(self.step_now(g, waited=vm.GATE_PATIENCE * 9))     # not alone: it goes on waiting

    def test_a_full_disk_is_waited_out(self):
        g = self.gate()
        g.limits["min_disk_mb"] = 1024
        use = lambda free: mock.Mock(free=free, total=2**40)
        with mock.patch.object(vm.shutil, "disk_usage", side_effect=lambda p: use(2**20)):
            self.assertIn("1 MB free in", self.step_now(g, waited=vm.GATE_PATIENCE * 9))
        self.assertIsNone(self.step_now(g))

    def test_who_works_does_not_pass_the_first_that_waits_for_memory(self):
        g = self.gate()                             # two places, one mission at work, another waiting for memory
        self.assertIsNone(self.step_now(g))
        self.other("waiting")
        self.assertIn("other is next", self.step_now(g))

    def test_a_disk_that_stays_full_pauses(self):
        g = self.gate()
        g.limits["min_disk_mb"] = 1024
        with mock.patch.object(vm.shutil, "disk_usage", return_value=mock.Mock(free=2**20, total=2**40)):
            with self.assertRaisesRegex(vm.Cut, "free some space"):
                g.take()
        self.assertEqual(self.saved()["waiting"], [])

    def test_what_counts_as_out_of_room(self):
        g = self.gate()
        full = "cp: x: " + os.strerror(vm.errno.ENOSPC)

        def runs(results, kills, verdicts=()):
            left = list(results)
            with mock.patch.object(vm, "GATE", g), mock.patch.object(vm, "oom_kills", side_effect=kills):
                got = vm.with_room(g.m, lambda: left.pop(0), verdicts)
            return got[0], len(results) - len(left)
        self.assertEqual(runs([(None, ""), (0, "")], [0, 1, 1]), (0, 2))        # hung after a kill
        self.assertEqual(runs([(None, "")], [0, 0]), (None, 1))                 # only too slow
        self.assertEqual(runs([(1, full), (0, "")], [0] * 9), (0, 2))
        self.assertEqual(runs([(1, full)] * 3, [0] * 9), (1, 3))                # a test's own words: red in the end
        self.assertEqual(runs([(4, "approve")], [0, 1], (3, 4)), (4, 1))

    def test_a_stop_request_leaves_the_queue(self):
        g = self.gate()
        self.memory(2, 30)
        Path(g.m.r("stop.request")).write_text("stop")
        self.assertFalse(g.take())
        self.assertEqual(self.saved()["waiting"], [])

    def test_a_gate_that_cannot_work_stops_nobody(self):
        g = self.gate()
        self.gate_dir.write_text("a file, not a folder")
        self.assertTrue(g.take())
        self.assertTrue(any("gate is off" in x for x in self.lines))

    def test_a_passing_error_keeps_the_gate(self):
        g = self.gate()
        real, left = vm.write_json, [2]

        def flaky(path, data):
            if left[0]:
                left[0] -= 1
                raise PermissionError("held by another program")
            real(path, data)
        with mock.patch.object(vm, "write_json", flaky):
            self.assertTrue(g.take())
        self.assertTrue(g.dir)
        self.assertEqual(len(self.saved()["working"]), 1)

    def test_a_mission_with_a_full_disk_holds_nobody_up(self):
        g = self.gate()
        self.limits.write_text('{"missions": 1, "min_disk_mb": 0}')
        g.limits = vm.machine_limits()
        self.other("waiting")
        st = self.saved()
        st["waiting"][0]["disk"] = True
        (self.gate_dir / "gate.json").write_text(json.dumps(st))
        self.assertIsNone(self.step_now(g))

    def test_mac_memory(self):
        vm_stat = ("Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free:  65536.\n"
                   "Pages active:  900000.\nPages inactive:  131072.\nPages speculative:  0.\nPages purgeable:  65536.\n")
        for level, short in (("1", False), ("2", True), ("4", True)):
            out = lambda *cmd: vm_stat if cmd[0] == "vm_stat" else "17179869184\n%s\n" % level
            with mock.patch.object(vm, "tool_output", out):
                got = vm.memory_mac()
            self.assertEqual(got, {"total": 16384, "free": 4096, "pressure": short})
            with mock.patch.object(vm, "memory", return_value=got):
                self.assertEqual(bool(vm.memory_short({"min_memory_mb": 2048})), short)
        with mock.patch.dict(os.environ), mock.patch.object(vm.sys, "platform", "darwin"), \
                mock.patch.object(vm, "tool_output", return_value=""):
            os.environ.pop("V1RUS_MEMINFO")
            self.assertIsNone(vm.memory())          # unreadable: no reason to wait
            self.assertGreaterEqual(vm.machine_limits()["heavy_missions"], 1)

    def test_windows_memory_counts_the_commit_limit(self):
        import ctypes

        def fill(ref):
            st = ref._obj
            self.assertEqual(ctypes.sizeof(st), 64)
            st.total, st.free, st.commit, st.commit_free = 16 << 30, 8 << 30, 20 << 30, 1 << 30
            return 1
        with mock.patch.object(ctypes, "windll", mock.Mock(**{"kernel32.GlobalMemoryStatusEx": fill}), create=True):
            self.assertEqual(vm.memory_windows(), {"total": 16384, "free": 1024})

    @unittest.skipIf(os.name == "nt", "ps")
    def test_a_process_is_told_from_a_later_one_on_macos(self):
        with mock.patch.object(vm.sys, "platform", "darwin"):
            mine = vm.process_id(os.getpid())
            self.assertTrue(mine)
            self.assertEqual(mine, vm.process_id(os.getpid()))
            self.assertIsNone(vm.process_id(999999999))

    LIGHT, HEAVY = {"mb": 100, "cores": 0.1, "group": None}, {"mb": 5000, "cores": 99, "group": None}

    @staticmethod
    def turn(mb, cores, s=600):
        return {"mb": mb, "cpu_s": cores * s, "s": s}

    def weighed(self, mb=100, cores=0.1, **limits):
        """A gate without a cap on the number of missions, for a mission of known weight."""
        self.limits.write_text(json.dumps(dict({"min_disk_mb": 0}, **limits)))
        g = self.gate()
        g.meter.turns = [self.turn(mb, cores)] * vm.METER_TURNS
        return g

    def test_light_missions_work_beside_the_heavy_ones(self):
        g = self.weighed()
        self.other(**self.HEAVY)
        self.other(**self.HEAVY)
        self.assertIsNone(self.step_now(g))
        g.meter.turns = [self.turn(5000, 99)] * vm.METER_TURNS
        self.assertEqual(self.step_now(g), "2 heavy missions at work (other, other), the limit is 2")

    def test_an_unmeasured_mission_is_heavy(self):
        g = self.weighed()
        self.other()
        self.other()                                # as written by a runner that does not measure
        self.assertIsNone(self.step_now(g))
        g.meter.turns.pop()
        self.assertIn("2 heavy missions", self.step_now(g))

    def test_expected_peaks_must_fit_into_the_missions_memory(self):
        g = self.weighed(mb=6000, max_memory_mb=10000)
        self.other(**self.HEAVY)
        self.assertIn("may need 10.7 GB of memory, the limit is 9.8", self.step_now(g))
        g.limits["max_memory_mb"] = 0
        self.assertIsNone(self.step_now(g))

    def test_free_memory_counts_what_the_others_have_not_taken_yet(self):
        g = self.weighed(mb=6000)
        self.other(**dict(self.HEAVY, group="/x"))
        self.memory(8, 30)
        for held, waits in ((0, True), (5000, False)):
            with mock.patch.object(vm, "group_memory", return_value=held):
                self.assertEqual(bool(self.step_now(g)), waits)

    def test_a_light_mission_passes_a_waiting_heavy_one(self):
        g = self.weighed()
        self.other(**self.HEAVY)
        self.other(**self.HEAVY)
        self.other("waiting", **self.HEAVY)
        for _ in range(vm.GATE_PASSES + 2):         # memory for both is left: it delays nobody
            self.assertIsNone(self.step_now(g))
        self.assertNotIn("passed", self.saved()["waiting"][0])

    def test_passing_is_limited_when_it_takes_what_the_first_waits_for(self):
        g = self.weighed(max_memory_mb=10050)
        self.other(**self.HEAVY)
        self.other("waiting", **self.HEAVY)
        for _ in range(vm.GATE_PASSES):
            self.assertIsNone(self.step_now(g))
        self.assertEqual(self.step_now(g), "other is next")

    def test_a_runner_that_counts_missions_is_not_passed_for_ever(self):
        g = self.weighed()
        self.other("waiting")                       # its entry has no "group"
        for _ in range(vm.GATE_PASSES):
            self.assertIsNone(self.step_now(g))
        self.assertEqual(self.step_now(g), "other is next")

    def test_known_weights_need_no_minute_between_them(self):
        g = self.weighed()
        self.other(joined=g.clock.now() - 5, **self.LIGHT)
        self.assertIsNone(self.step_now(g))

    def test_the_number_of_missions_can_still_be_capped(self):
        g = self.weighed(missions=1)
        self.other(**self.LIGHT)
        self.assertIn("the limit is 1", self.step_now(g))

    def work(self, meter, *parts, mb=1000):
        """One turn of `parts`: (seconds, processors in use)."""
        meter.begin()
        self.run_parts(meter, *parts, mb=mb)
        meter.end()

    def run_parts(self, meter, *parts, mb=1000):
        """-> how often the others were told."""
        told = 0
        for seconds, cores in parts:
            for _ in range(0, seconds, vm.METER_POLL):
                told += meter.sample(self.now, mb, self.cpu)
                self.now += vm.METER_POLL
                self.cpu += vm.METER_POLL * cores
        return told + meter.sample(self.now, mb, self.cpu)

    def new_meter(self):
        self.now, self.cpu = 1000, 500              # the clock and the unit's counter do not start at 0
        patch = mock.patch.object(vm.os, "cpu_count", return_value=16)
        patch.start()
        self.addCleanup(patch.stop)
        meter = vm.Meter(self.weighed().m, "/x")
        self.assertEqual(meter.turns, [])
        return meter

    def test_the_meter_learns_the_weight_from_the_last_turns(self):
        meter = self.new_meter()
        for turn in range(vm.METER_TURNS):
            self.assertEqual(meter.weight(), {})
            self.work(meter, (80, 3), mb=1000 + turn)
        self.assertEqual(meter.weight(), {"mb": 1001, "cores": 3})
        meter.begin()
        self.assertTrue(meter.sample(self.now, 3000, self.cpu))     # more than expected: the others learn it at once
        self.assertFalse(meter.sample(self.now, 3100, self.cpu))
        self.assertEqual(self.restarted(meter).weight(), {"mb": 3000, "cores": 3})     # killed: its memory still counts
        meter.end()
        for _ in range(vm.METER_KEEP + 1):
            self.work(meter, (80, 0), mb=10)
        self.assertEqual(meter.weight(), {"mb": 10, "cores": 0})    # old turns are forgotten

    def test_builds_in_bursts_are_light_and_a_sustained_load_is_heavy(self):
        meter = self.new_meter()
        for _ in range(vm.METER_TURNS):
            self.work(meter, (900, 0.3), (180, 10), (600, 0.3))
        self.assertEqual((meter.weight()["cores"], vm.heavy(meter.weight())), (1.3, False))
        for _ in range(vm.METER_KEEP):
            self.work(meter, (900, 6))
        self.assertTrue(vm.heavy(meter.weight()))

    def test_one_short_turn_of_builds_does_not_make_a_mission_heavy(self):
        meter = self.new_meter()
        for _ in range(3):
            self.work(meter, (900, 1))
        self.work(meter, (120, 14))
        self.assertFalse(vm.heavy(meter.weight()))

    def test_the_running_turn_counts_by_its_length(self):
        meter = self.new_meter()
        for _ in range(vm.METER_TURNS):
            self.work(meter, (600, 1))
        meter.begin()
        self.assertEqual(self.run_parts(meter, (300, 8), (300, 0), (300, 8), (300, 0)), 0)      # bursts: no flips
        self.assertEqual(self.run_parts(meter, (3000, 8)), 1)       # it goes on and on: told once
        self.assertTrue(vm.heavy(meter.weight()))

    def test_the_first_seconds_of_a_turn_say_nothing(self):
        meter = self.new_meter()
        for _ in range(vm.METER_TURNS):
            self.work(meter, (60, 1))
        meter.begin()
        self.assertEqual(self.run_parts(meter, (40, 16)), 0)
        self.assertEqual(meter.weight()["cores"], 1)

    def test_a_short_turn_is_no_measurement_and_the_wait_after_it_does_not_count(self):
        meter = self.new_meter()
        self.work(meter, (30, 6))
        self.assertEqual(meter.turns, [])
        self.assertFalse(meter.sample(self.now + 500, 9000, self.cpu))      # it waits for its turn
        self.now += 1000
        self.work(meter, (30, 2))
        self.assertEqual(meter.turns, [self.turn(1000, 4, 60)])

    def restarted(self, meter):
        """The meter of a runner that starts after this one was killed."""
        return vm.Meter(mock.Mock(r=lambda name: meter.path), "/x")

    def test_memory_that_grows_again_after_old_peaks_are_forgotten_is_told(self):
        g, self.now, self.cpu = self.weighed(), 0, 0
        meter = g.meter
        meter.turns, meter.group = [], "/x"
        for mb in (6000,) * vm.METER_TURNS + (500,) * vm.METER_KEEP:
            self.work(meter, (80, 1), mb=mb)
        self.assertIsNone(self.step_now(g))
        self.assertEqual(self.saved()["working"][0]["mb"], 500)
        meter.begin()
        self.assertEqual(self.run_parts(meter, (40, 8), mb=5800), 1)
        g.locked(g.reweigh)
        self.assertEqual(self.saved()["working"][0]["mb"], 5800)

    def test_a_killed_runner_keeps_the_load_of_its_turn(self):
        meter = self.new_meter()
        self.work(meter, (600, 1))
        meter.begin()
        self.run_parts(meter, (28 * 60 + 30, 8))
        got = self.restarted(meter).turns[-1]
        self.assertGreaterEqual(got["s"], 28 * 60 - vm.METER_POLL)
        self.assertEqual(got["cpu_s"], got["s"] * 8)

    def test_a_short_turn_of_a_killed_runner_says_nothing_about_the_load(self):
        meter = self.new_meter()
        self.work(meter, (600, 1))
        meter.begin()
        self.run_parts(meter, (30, 16))
        self.run_parts(meter, (0, 0), mb=3000)      # the memory grows: the turn so far is saved
        meter = self.restarted(meter)
        self.assertEqual(meter.turns[-1], self.turn(3000, 16, 30))
        self.assertEqual(meter.weight(), {"mb": 3000})              # one turn is measured, not two
        self.work(meter, (600, 1))
        self.assertEqual(meter.weight(), {"mb": 3000, "cores": 1})

    def test_peaks_kept_by_an_older_runner_are_no_averages(self):
        old = self.new_meter()
        Path(old.path).write_text(json.dumps({"turns": [{"mb": 5337.6, "cores": 9.7}, {"mb": 97.7, "cores": 0.4}],
                                              "live": {"mb": 6000, "cores": 8.0}}))
        meter = vm.Meter(mock.Mock(r=lambda name: old.path), "/x")
        self.assertEqual(meter.weight(), {"mb": 6000})              # the memory is known, the load is not
        self.assertTrue(vm.heavy(meter.weight()))
        for _ in range(vm.METER_TURNS):
            self.assertNotIn("cores", meter.weight())
            self.work(meter, (600, 1))
        self.assertEqual(meter.weight(), {"mb": 6000, "cores": 1})

    def test_runners_of_three_versions_share_the_gate(self):
        g = self.weighed(cores=99)
        with mock.patch.object(vm.os, "cpu_count", return_value=16):
            self.other()                                            # 6.29: no weight
            self.other(mb=100, cores=2.0, group=None)               # 6.30, a peak below the limit: light for certain
            self.other(mb=100, cores=1.3, group=None)               # this version, an average
            self.assertIsNone(self.step_now(g))
            g.release()
            g.clock.sleep(vm.GATE_SETTLE)
            self.other(mb=100, cores=9.7, group=None)               # 6.30, a peak: heavy, as it is for itself
            self.assertIn("2 heavy missions", self.step_now(g))
            g.meter.turns = [self.turn(100, 1.3)] * vm.METER_TURNS
            self.assertIsNone(self.step_now(g))
        self.assertEqual(self.saved()["working"][-1]["cores"], 1.3)     # where a 6.30 runner looks for it

    def test_what_cannot_be_measured_stays_heavy(self):
        m = self.weighed().m
        for group in (None, "/x"):                  # no unit of its own; a unit whose numbers cannot be read
            meter = vm.Meter(m, group)
            for _ in range(10):
                meter.end()
                meter.begin()
            self.assertEqual((meter.weight(), vm.Meter(m, group).turns), ({}, []))

    def test_a_growing_mission_tells_the_others(self):
        g = self.weighed()
        self.assertIsNone(self.step_now(g))
        g.meter.group = "/x"
        g.meter.begin()
        self.assertTrue(g.meter.sample(2, 9000, 0))
        g.locked(g.reweigh)
        self.assertEqual(self.saved()["working"][0]["mb"], 9000)

    def cap(self, show="", code=0):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return mock.Mock(stdout=show, stderr="no bus\n", returncode=code)
        with mock.patch.object(vm.subprocess, "run", run):
            problem = vm.cap_missions()
        return problem, [c[4:] for c in calls if "set-property" in c]

    def test_the_cap_follows_the_computer_and_the_limits_file(self):
        self.assertEqual(self.cap(), (None, [["v1rus.slice", "CPUWeight=30"],
                                             ["v1rus-mission.slice", "MemoryMax=18022M", "MemorySwapMax=6553M"]]))
        self.limits.write_text('{"max_memory_mb": 8000, "max_swap_mb": 0}')
        self.assertEqual(self.cap()[1][1][1:], ["MemoryMax=8000M", "MemorySwapMax=0M"])
        self.limits.write_text('{"max_memory_mb": 0}')
        self.assertEqual(self.cap()[1][1][1:], ["MemoryMax=infinity", "MemorySwapMax=infinity"])

    def test_the_cap_leaves_a_slice_the_person_configured(self):
        own = "FragmentPath=/home/x/.config/systemd/user/v1rus-mission.slice\nDropInPaths=\n"
        self.assertEqual(self.cap(own)[1], [["v1rus.slice", "CPUWeight=30"]])
        ours = ("FragmentPath=\nDropInPaths=/usr/lib/systemd/user/slice.d/10-defaults.conf "
                "/run/user/1/systemd/user.control/v1rus-mission.slice.d/50-MemoryMax.conf\n")
        self.assertEqual(len(self.cap(ours)[1]), 2)
        self.assertEqual(self.cap(code=1)[0], "no bus")

    def test_limits_file_is_checked(self):
        self.limits.write_text('{"missions": 0, "min_memory_mb": "x", "min_disk_mb": 5, "max_memory_mb": Infinity}')
        got = vm.machine_limits()
        self.assertIsNone(got["missions"])
        self.assertEqual(got["heavy_missions"], 2)
        self.assertGreater(got["min_memory_mb"], 0)
        self.assertEqual(got["min_disk_mb"], 5)
        self.assertLess(got["max_memory_mb"], 2**40)

    def test_a_check_killed_for_memory_runs_again(self):
        g = self.gate()
        flag = Path(self.tmp.name) / "ran"
        cmd = 'test -e "%s" && exit 0; touch "%s"; exit 101' % (flag, flag)
        with mock.patch.object(vm, "GATE", g), mock.patch.object(vm, "oom_kills", side_effect=[0, 1, 1]):
            self.assertEqual(vm.execute(g.m, cmd, 1)[0], 0)
        self.assertIn("ran out of memory; it runs again", self.lines[0])

    def test_a_check_that_keeps_dying_says_why_and_a_red_one_runs_once(self):
        g = self.gate()
        runs = Path(self.tmp.name) / "runs"
        cmd = 'echo x >> "%s"; exit 101' % runs
        with mock.patch.object(vm, "GATE", g), mock.patch.object(vm, "oom_kills", side_effect=range(20)):
            with self.assertRaisesRegex(vm.Cut, "ran out of memory"):
                vm.execute(g.m, cmd, 1)
        self.assertEqual(len(runs.read_text().split()), 1 + vm.STARVED_RERUNS)
        runs.unlink()
        with mock.patch.object(vm, "GATE", g), mock.patch.object(vm, "oom_kills", return_value=4):
            code, _ = vm.execute(g.m, cmd, 1)
        self.assertEqual((code, len(runs.read_text().split())), (101, 1))
        with mock.patch.object(vm, "GATE", g), mock.patch.object(vm, "oom_kills", side_effect=range(20)), \
                mock.patch.object(g, "take", return_value=False), self.assertRaisesRegex(vm.Cut, "^stop$"):
            vm.execute(g.m, cmd, 1)

    def test_a_mission_runs_through_the_gate_and_leaves_it(self):
        self.mission([step("S1")])
        r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.saved()["working"], [])

    def killed_runner(self, unit, died=None):
        self.mission([step("S1")])
        rt = self.proj / ".claude/tasks/demo/runtime"
        rt.mkdir(exist_ok=True)
        st = {"status": "running", "pid": 999999999, "sessions": 1, "unit": unit, "current": "S1",
              "child_session": {"id": "abc", "step": "S1", "n": 1}, "ms": {"M1": dict(vm.new_ms(), sessions=1)}}
        if died:
            st["died"] = {"step": "S1", "sha": self.git("rev-parse", "HEAD"), "n": died}
        (rt / "runner.json").write_text(json.dumps(st))

    def test_the_third_kill_on_one_step_pauses_and_a_resume_goes_on(self):
        self.killed_runner("u1", died=2)
        with mock.patch.dict(os.environ, V1RUS_MISSION_UNIT="u1"):
            r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr)
        self.assertIn("killed 3 times in a row on step S1", self.log())
        self.assertEqual(self.calls(), [])
        with mock.patch.dict(os.environ, V1RUS_MISSION_UNIT="u2"):
            r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--resume", self.calls()[0]["argv"])

    def test_a_restart_goes_on_and_does_not_use_the_session_budget(self):
        self.killed_runner("u1")
        with mock.patch.dict(os.environ, V1RUS_MISSION_UNIT="u1"):
            r = self.run_mission(["done", "done"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["ms"]["M1"]["sessions"], 1)

    def test_a_stop_while_waiting_keeps_the_cut_off_session(self):
        self.killed_runner("u1")
        with mock.patch.dict(os.environ, V1RUS_MISSION_UNIT="u1"):
            r = self.run_mission(["interrupted_by_stop"])
        self.assertEqual(self.state()["status"], "stopped", r.stdout + r.stderr)
        self.assertEqual(self.state()["child_session"]["id"], "abc")

    def test_a_check_out_of_room_pauses_and_is_applied_again(self):
        self.mission([step("S1")])
        code = ("import importlib.machinery as a, importlib.util as b, itertools, sys; l = a.SourceFileLoader('vm', %r); "
                "vm = b.module_from_spec(b.spec_from_loader('vm', l)); l.exec_module(vm); n = itertools.count(); "
                "vm.oom_kills = lambda: next(n); vm.execute_once = lambda *a: (137, 'killed'); "
                "sys.exit(vm.main(['run', 'demo', '--project', %r]))" % (str(vm.__file__), str(self.proj)))
        real = subprocess.run
        fake = lambda cmd, **kw: real([sys.executable, "-c", code] if "run" in cmd and "demo" in cmd else cmd, **kw)
        with mock.patch.object(subprocess, "run", fake):
            r = self.run_mission(["done"])
        self.assertEqual(r.returncode, 6, r.stdout + r.stderr)
        self.assertIn("ran out of memory", self.log())
        self.assertNotIn("applied", self.state())
        r = self.run_mission(["done"])              # the final session: the step's own outcome is replayed
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([c["step"] for c in self.calls()], ["S1", "final"])


del MissionCase                                 # imported for its helpers: its tests run in their own module

if __name__ == "__main__":
    unittest.main()
