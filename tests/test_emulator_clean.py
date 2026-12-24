"""Tests for plugins/v1rus-android/scripts/v1rus-emulator-clean."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins" / "v1rus-android" / "scripts" / "v1rus-emulator-clean"
FAKE_SYSTEMCTL = '#!/bin/sh\necho "$@" >> "%s"\nexit %d\n'


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
class EmulatorClean(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.folder = self.base / "android"
        self.folder.mkdir()
        self.calls = self.base / "calls"
        (self.base / "bin").mkdir()
        self.systemctl(0)
        self.vars = dict(os.environ, V1RUS_EMULATOR_TMP=str(self.folder), XDG_CONFIG_HOME=str(self.base / "config"),
                         XDG_DATA_HOME=str(self.base / "share"), CLAUDE_PLUGIN_DATA=str(self.base / "data"),
                         PATH="%s:%s" % (self.base / "bin", os.environ["PATH"]))
        self.units = self.base / "config/systemd/user"

    def systemctl(self, code):
        f = self.base / "bin" / "systemctl"
        f.write_text(FAKE_SYSTEMCTL % (self.calls, code))
        f.chmod(0o755)

    def run_it(self, *args, script=SCRIPT):
        return subprocess.run([sys.executable, str(script)] + list(args), env=self.vars, capture_output=True, text=True,
                              timeout=30)

    def put(self, name, age=3600, size=0):
        p = self.folder / name
        with open(p, "wb") as f:
            if size:
                os.posix_fallocate(f.fileno(), 0, size)
        os.utime(p, (time.time() - age,) * 2)
        return p

    def left(self):
        return sorted(p.name for p in self.folder.iterdir())

    def test_only_closed_files_of_the_emulator_go(self):
        self.put("emulator-abc123.qcow2")
        self.put("emulator-abc124")
        for name in ("notes.txt", "emulator-toolong1.qcow2", "emulator-abc125.img"):
            self.put(name)
        (self.folder / "emulator-link01").symlink_to("/etc/hosts")
        used = self.put("emulator-used01.qcow2")
        before = self.left()
        with open(used):
            self.assertIn("would remove 2", self.run_it("--dry-run").stdout)
            self.assertEqual(self.left(), before)
            self.assertIn("removed 2", self.run_it().stdout)
        self.assertEqual(self.left(), sorted(["notes.txt", "emulator-toolong1.qcow2", "emulator-abc125.img",
                                              "emulator-link01", "emulator-used01.qcow2"]))

    def test_a_new_file_stays_while_an_emulator_runs(self):
        fake = self.base / "qemu-system-x86"
        shutil.copy(shutil.which("sleep"), fake)
        p = subprocess.Popen([str(fake), "30"])
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.put("emulator-new001", age=5)
        self.put("emulator-old001")
        self.run_it()
        self.assertEqual(self.left(), ["emulator-new001"])
        quick = self.base / "quick"                 # the service waits until the young one is old enough
        quick.write_text(SCRIPT.read_text().replace("\nYOUNG = 60\n", "\nYOUNG = 7\n"))
        self.assertIn("removed 1", self.run_it("--service", script=quick).stdout)
        self.assertEqual(self.left(), [])

    def test_a_process_name_cut_in_a_letter_breaks_nothing(self):
        fake = self.base / "программа"               # 15 bytes of it end inside a letter
        shutil.copy(shutil.which("sleep"), fake)
        p = subprocess.Popen([str(fake), "30"])
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.put("emulator-abc123")
        r = self.run_it("--hook")
        self.assertEqual((r.returncode, r.stderr, self.left()), (0, "", []))

    def test_a_link_in_place_of_the_folder_is_not_followed(self):
        self.put("emulator-config")
        link = self.base / "link"
        link.symlink_to(self.folder)
        self.vars["V1RUS_EMULATOR_TMP"] = str(link)
        self.run_it()
        self.assertEqual(self.left(), ["emulator-config"])

    def test_the_service_is_installed_updated_and_removed(self):
        self.assertEqual(self.run_it("install").returncode, 0)
        copy = self.base / "share/v1rus/v1rus-emulator-clean"
        self.assertEqual(copy.read_bytes(), SCRIPT.read_bytes())
        self.assertIn(str(copy), (self.units / "v1rus-emulator-clean.service").read_text())
        self.assertIn("enable --now v1rus-emulator-clean.path", self.calls.read_text())
        unit = self.units / "v1rus-emulator-clean.service"
        for old, replaced in (("VERSION = 0\n", True), ("VERSION = 999\n", False)):
            copy.write_text(old)
            unit.write_text("old")
            self.assertEqual(self.run_it("--hook").stdout, "")
            self.assertEqual(copy.read_bytes() == SCRIPT.read_bytes(), replaced)
            self.assertEqual("ExecStart" in unit.read_text(), replaced)
        self.run_it("uninstall")
        self.assertFalse(copy.exists())
        self.assertEqual(list(self.units.iterdir()), [])

    def test_without_systemd_nothing_is_installed(self):
        self.systemctl(1)
        self.assertEqual(self.run_it("install").returncode, 1)
        self.assertFalse(self.units.exists())

    def test_the_hook_offers_the_service_once_and_only_after_a_lot(self):
        self.put("emulator-abc123")
        self.assertEqual(self.run_it("--hook").stdout, "")
        script = self.base / "script"               # the same with a lower threshold, not half a gigabyte of files
        script.write_text(SCRIPT.read_text().replace("MUCH = 500 * 10**6", "MUCH = 10**6"))
        outs = []
        for _ in range(2):
            self.put("emulator-abc123.qcow2", size=2 * 10**6)
            outs.append(self.run_it("--hook", script=script).stdout)
            self.assertEqual(self.left(), [])
        self.assertIn("install", json.loads(outs[0])["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(outs[1], "")


if __name__ == "__main__":
    unittest.main()
