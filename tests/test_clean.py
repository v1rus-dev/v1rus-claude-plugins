"""Tests for plugins/v1rus-core/scripts/v1rus-clean on temporary repositories."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "plugins" / "v1rus-core" / "scripts" / "v1rus-clean"
MB = 1024 * 1024
DAY = 86400
NOW = time.time() + 200 * DAY                   # the cleaner's clock: every file made by a test is 200 days old


class CleanCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.proj = self.base / "proj"
        self.proj.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        (self.proj / ".gitignore").write_text("build/\n.env\ndata\nvendor/\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "init")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-C", str(cwd or self.proj)] + list(args), check=True, capture_output=True,
                              text=True).stdout

    def put(self, path, size=10, days=100, magic=b""):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            f.write(magic)
            f.truncate(size)                    # sparse: a big file costs no disk
        t = NOW - days * DAY
        os.utime(path, (t, t))
        return path

    def task(self, slug, days, status="done", final="done", root=None):
        """A mission folder with an 8 MB package, a 6 MB log and a small note in runtime/."""
        d = (root or self.proj) / ".claude" / "tasks" / slug
        rt = d / "runtime"
        rt.mkdir(parents=True)
        (d / "mission.json").write_text(json.dumps({"final": {"status": final}}))
        (rt / ".gitignore").write_text("*\n")
        (rt / "runner.log").write_text("log\n")
        self.put(rt / "gate" / "app.apk", 8 * MB)
        self.put(rt / "gate" / "device.txt", 6 * MB)
        self.put(rt / "note.txt")
        (rt / "runner.json").write_text(json.dumps({"status": status}))
        t = NOW - days * DAY
        os.utime(rt / "runner.json", (t, t))
        return rt

    def config(self, **storage):
        (self.proj / ".claude").mkdir(exist_ok=True)
        (self.proj / ".claude" / "acceptance.config.json").write_text(json.dumps({"storage": storage}))
        self.git("add", "-f", ".claude/acceptance.config.json")
        self.git("commit", "-qm", "settings", "--allow-empty", "--", ".claude/acceptance.config.json")

    def clean(self, *args, cwd=None, now=NOW, **env):
        r = subprocess.run([sys.executable, str(CLEAN)] + list(args) + ["--project", str(cwd or self.proj)],
                           capture_output=True, text=True, timeout=60, env=dict(os.environ, V1RUS_CLEAN_NOW=str(now), **env))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def left(self, rt):
        return sorted(str(p.relative_to(rt)) for p in rt.rglob("*") if p.is_file())


class TestRuntime(CleanCase):
    def test_build_outputs_go_after_three_days_the_rest_after_fourteen(self):
        fresh, mid, old = self.task("a", 1), self.task("b", 5), self.task("c", 20)
        self.clean()
        self.assertEqual(len(self.left(fresh)), 6)
        self.assertEqual(self.left(mid), [".gitignore", "gate/device.txt", "note.txt", "runner.json", "runner.lock", "runner.log"])
        self.assertEqual(self.left(old), [".gitignore", "runner.json", "runner.lock", "runner.log"])
        self.assertFalse((old / "gate").exists())
        log = (self.proj / ".claude/reports/clean.log").read_text()
        self.assertIn("b/runtime/gate/app.apk", log)
        self.assertNotIn(".claude/reports", self.git("status", "--porcelain", "-uall"))

    def test_a_build_output_is_known_by_its_content_too(self):
        rt = self.task("a", 5)
        self.put(rt / "server", 6 * MB, magic=b"\x7fELF")
        self.put(rt / "small.apk", 1 * MB)
        self.clean()
        self.assertFalse((rt / "server").exists())
        self.assertTrue((rt / "small.apk").exists())

    def test_unfinished_tasks_are_kept_whatever_their_size(self):
        self.config(limit_mb=1)
        kept = [self.task(s, 90, status=s, final="todo") for s in ("running", "blocked", "paused", "stopped", "budget")]
        kept.append(self.task("reopened", 90, final="todo"))
        self.clean()
        for rt in kept:
            self.assertEqual(len(self.left(rt)), 6, rt)

    def test_a_live_runner_keeps_its_files(self):
        import fcntl
        rt = self.task("a", 90)
        with open(rt / "runner.lock", "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.clean()
            self.assertTrue((rt / "gate/app.apk").exists())
        self.clean()
        self.assertFalse((rt / "gate/app.apk").exists())

    def test_the_limit_takes_the_oldest_finished_first(self):
        self.config(limit_mb=22)
        older, newer = self.task("older", 2), self.task("newer", 1)
        self.clean()
        self.assertFalse((older / "gate/app.apk").exists())
        self.assertTrue((older / "gate/device.txt").exists())     # 28 MB - 8 MB is within the limit
        self.assertEqual(len(self.left(newer)), 6)

    def test_tracked_files_and_links_are_never_touched(self):
        rt = self.task("a", 90)
        self.git("add", "-f", str(rt / "note.txt"))
        self.git("commit", "-qm", "tracked")
        outside = self.put(self.base / "outside" / "big.apk", 8 * MB)
        (rt / "link.apk").symlink_to(outside)
        (rt / "dir").symlink_to(outside.parent)
        elsewhere = self.task("x", 90, root=self.base / "elsewhere")
        (self.proj / ".claude/tasks/linked").symlink_to(elsewhere.parent)
        self.clean()
        self.assertTrue((rt / "note.txt").exists())
        self.assertTrue(outside.exists() and (rt / "link.apk").is_symlink() and (rt / "dir").is_symlink())
        self.assertEqual(len(self.left(elsewhere)), 6)

    def test_a_repository_or_worktree_inside_runtime_is_kept(self):
        rt = self.task("a", 90)
        self.git("worktree", "add", "-q", str(rt / "wt"), "-b", "inner")
        work = self.put(rt / "wt/new.py")
        self.git("clone", "-q", "--bare", str(self.proj), str(rt / "bare"))
        self.git("clone", "-q", str(self.proj), str(rt / "copy"))
        (rt / "wt/empty").mkdir()
        for _ in range(3):
            self.clean()
        self.git("rev-parse", "HEAD", cwd=rt / "bare")                  # still a working repository
        self.assertTrue((rt / "wt/empty").exists())
        self.assertTrue(work.exists() and (rt / "wt/.gitignore").exists())
        self.assertTrue((rt / "bare/HEAD").exists() and (rt / "copy/.git/HEAD").exists())
        self.assertFalse((rt / "note.txt").exists())

    def test_nothing_goes_when_git_cannot_say_what_is_tracked(self):
        rt = self.task("a", 90)
        self.git("add", "-f", str(rt / "note.txt"))
        self.git("commit", "-qm", "tracked")
        self.clean(GIT_INDEX_FILE=str(self.base / "other-index"))      # inherited from a git hook: ignored
        self.assertTrue((rt / "note.txt").exists())
        late = self.put(rt / "late.txt")
        (self.proj / ".git/index").unlink()
        self.assertIn("nothing was cleaned", self.clean())
        self.assertTrue(late.exists() and (rt / "note.txt").exists())

    def test_odd_names_and_other_spellings_of_a_tracked_file_are_kept(self):
        rt = self.task("a", 90)
        odd = [os.fsencode(str(rt)) + b"/" + n for n in (b"a\rb", b"\xff.txt", b"new\nline", b"[x]*")]
        for n in list(odd):
            try:
                open(n, "w").close()
            except OSError:                                             # macOS takes only valid UTF-8 names
                odd.remove(n)
        self.assertGreaterEqual(len(odd), 3)
        self.git("add", "-f", ".claude")
        self.git("commit", "-qm", "tracked")
        upper = self.put(rt / "NOTE.TXT")                               # note.txt on a case-insensitive disk
        self.clean()
        self.assertTrue(all(os.path.exists(n) for n in odd))
        self.assertTrue(upper.exists())

    def test_a_task_taken_up_again_after_planning_keeps_its_files(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("v1rus_clean", str(CLEAN))
        vc = importlib.util.module_from_spec(importlib.util.spec_from_loader("v1rus_clean", loader))
        loader.exec_module(vc)
        rt = self.task("a", 90)
        self.put(self.proj / "build/out.bin")
        self.config(rebuildable=["build"])
        repo = vc.Repo(str(self.proj))
        items, _ = vc.plan(repo, NOW)
        self.assertEqual(len(items), 4)
        (rt / "runner.json").write_text('{"status": "running"}')
        self.assertEqual(vc.sweep(repo, items, 3, NOW), 0)
        self.assertTrue((rt / "note.txt").exists() and (self.proj / "build/out.bin").exists())
        (rt / "runner.json").write_text('{"status": "done"}')
        t = NOW - 60                                                    # a build has just written into it
        os.utime(self.put(self.proj / "build/new.bin"), (t, t))
        vc.sweep(repo, items, 3, NOW)
        self.assertTrue((self.proj / "build/new.bin").exists())
        self.assertFalse((rt / "note.txt").exists())
        self.assertIn("kept, it changed", (self.proj / ".claude/reports/clean.log").read_text())

    def test_a_folder_changed_during_the_move_is_never_thrown_away(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("v1rus_clean", str(CLEAN))
        vc = importlib.util.module_from_spec(importlib.util.spec_from_loader("v1rus_clean", loader))
        loader.exec_module(vc)
        self.put(self.proj / "build/out.bin")
        self.config(rebuildable=["build"])
        repo = vc.Repo(str(self.proj))
        items, _ = vc.plan(repo, NOW)
        real, calls = vc.check_tree, []

        def busy(path, *a):                                             # the second look finds a change, and a
            calls.append(path)                                          # build has made the folder anew meanwhile
            if len(calls) < 2:
                return real(path, *a)
            self.put(self.proj / "build/new.bin")
            return None
        vc.check_tree = busy
        self.assertEqual(vc.sweep(repo, items, 3, NOW), 0)
        self.clean(now=NOW - 100 * DAY)
        self.assertTrue((self.proj / "build/new.bin").exists() or not (self.proj / "build").exists())
        self.assertEqual(len(list((self.proj / ".git/v1rus-trash").glob("*.kept/out.bin"))), 1)

    def test_no_log_no_deletion(self):
        rt = self.task("a", 90)
        self.config()
        (self.proj / ".claude/reports").write_text("in the way")
        self.assertIn("cleaning stopped", self.clean())
        self.assertTrue((rt / "note.txt").exists())
        (self.proj / ".claude/reports").unlink()
        (self.proj / ".git/info").mkdir(exist_ok=True)
        (self.proj / ".git/info/exclude").write_bytes(b"\xff\n")
        self.clean()
        self.assertFalse((rt / "note.txt").exists())

    def test_a_submodule_is_cleaned_like_a_project(self):
        outer = self.base / "outer"
        outer.mkdir()
        self.git("init", "-q", cwd=outer)
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(self.proj), "sub", cwd=outer)
        rt = self.task("a", 90, root=outer / "sub")
        self.clean(cwd=outer / "sub")
        self.assertFalse((rt / "note.txt").exists())

    def test_worktrees_are_cleaned_and_logged_in_the_main_checkout(self):
        tree = self.base / "tree"
        self.git("worktree", "add", "-q", str(tree), "-b", "other")
        rt = self.task("a", 90, root=tree)
        self.clean(cwd=tree)
        self.assertFalse((rt / "note.txt").exists())
        self.assertTrue((self.proj / ".claude/reports/clean.log").exists())

    def test_dry_run_deletes_nothing(self):
        rt = self.task("a", 90)
        self.assertIn("app.apk", self.clean("--dry-run"))
        self.assertEqual(len(self.left(rt)), 6)
        self.assertFalse((self.proj / ".claude/reports").exists())

    def test_two_cleaners_at_once(self):
        import fcntl
        rt = self.task("a", 90)
        with open(self.proj / ".git/v1rus-clean.lock", "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.assertIn("another cleaner", self.clean())
        self.assertEqual(len(self.left(rt)), 6)


class TestReports(CleanCase):
    def home(self, slug, days, verdict="PASS"):
        h = self.proj / ".claude" / "reports" / slug
        for rel in ("runs/r1/logs/a.log", "runs/r1/artifacts/shot.png", "runs/r1/result.json", "REPORT.html", "reviews/final.json"):
            self.put(h / rel, days=days)
        if verdict:
            self.put(h / "finish.json", days=days).write_text(json.dumps({"verdict": verdict}))
            os.utime(h / "finish.json", (NOW - days * DAY,) * 2)
        return h

    def test_logs_go_after_fourteen_days_the_pages_after_half_a_year(self):
        fresh, mid, old = self.home("a", 5), self.home("b", 20, "PARTIAL"), self.home("c", 200)
        self.clean()
        self.assertEqual(len(self.left(fresh)), 6)
        self.assertEqual([x for x in self.left(mid) if x != "run.lock"], ["REPORT.html", "finish.json", "reviews/final.json", "runs/r1/result.json"])
        self.assertFalse(old.exists())

    def test_a_task_without_an_accepted_finish_is_kept(self):
        homes = self.home("a", 400, None), self.home("b", 400, "FAIL")
        self.clean()
        self.assertEqual([len(self.left(h)) for h in homes], [5, 6])

    def test_a_running_check_keeps_them(self):
        import fcntl
        h = self.home("a", 400)
        with open(h / "run.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            os.utime(h / "run.lock", (NOW - 400 * DAY,) * 2)
            self.clean()
        self.assertTrue((h / "REPORT.html").exists())

    def test_a_link_leads_nowhere(self):
        real = self.put(self.base / "mine" / "x.txt", days=400).parent
        h = self.home("a", 400)
        os.symlink(real, h / "runs" / "r1" / "logs" / "link")
        os.symlink(real, self.proj / ".claude" / "reports" / "b")
        self.clean()
        self.assertTrue((real / "x.txt").exists())


class TestRebuildable(CleanCase):
    def test_a_branch_of_somebody_else_names_nothing_to_delete(self):
        self.git("checkout", "-qb", "theirs")
        self.put(self.proj / "build/diary.md", days=100)
        self.config(rebuildable=["build"], build_days=0)
        self.assertIn("waits until the main branch lists it", self.clean())
        self.assertTrue((self.proj / "build/diary.md").exists())
        self.git("branch", "-f", "main", "HEAD")
        self.put(self.proj / "build/new.md", days=1)
        self.clean()                                                     # agreed, but 0 days are not
        self.assertTrue((self.proj / "build/new.md").exists())

    def test_a_planted_log_link_is_not_followed(self):
        target = self.put(self.base / "zshrc")
        (self.proj / ".claude/reports").mkdir(parents=True)
        os.symlink(target, self.proj / ".claude/reports/clean.log")
        self.put(self.proj / "build/out.bin")
        self.config(rebuildable=["build"])
        subprocess.run([sys.executable, str(CLEAN), "--project", str(self.proj)], capture_output=True,
                       env=dict(os.environ, V1RUS_CLEAN_NOW=str(NOW)))
        self.assertEqual(target.stat().st_size, 10)

    def test_an_idle_recorded_output_goes(self):
        self.put(self.proj / "build/out.bin", 100, days=10)
        self.put(self.proj / "app/build/out.bin", 100, days=1)
        self.config(rebuildable=["build", "app/build"])
        self.clean()
        self.assertFalse((self.proj / "build").exists())
        self.assertTrue((self.proj / "app/build/out.bin").exists())      # touched yesterday: may be in use

    def test_nothing_goes_while_a_mission_runs(self):
        self.put(self.proj / "build/out.bin", 100, days=10)
        self.task("a", 0, status="running", final="todo")
        self.config(rebuildable=["build"])
        self.clean()
        self.assertTrue((self.proj / "build/out.bin").exists())

    def test_doubtful_entries_are_refused(self):
        outside = self.put(self.base / "outside/f", days=10)
        self.put(self.proj / "src/f", days=10)
        self.put(self.proj / "build/keep.txt", days=10)
        self.git("add", "-f", "build/keep.txt")
        self.git("commit", "-qm", "tracked")
        self.put(self.proj / "vendor/lib/.git/HEAD", days=10)
        self.put(self.proj / ".env/f", days=10)
        (self.proj / "data").symlink_to(outside.parent)
        self.config(rebuildable=["../outside", str(outside.parent), "src", "build", "vendor", ".env", "data", ".", "",
                                 ".git", ".claude", 7])

        def listing():
            return {str(p) for p in self.base.rglob("*") if "/.git/" not in str(p.relative_to(self.base)) or "vendor" in str(p)}
        before = listing()
        out = self.clean()
        self.assertEqual(out.count("storage.rebuildable"), 12, out)
        self.assertEqual(before, listing())

    def test_settings_that_cannot_be_read_mean_that_nothing_goes(self):
        rt = self.task("a", 90)
        self.config()
        cfg = self.proj / ".claude/acceptance.config.json"
        for text in ("{ half", "[]", '{"storage": 1}', '{"storage": {"runtime_days": "365"}}', '{"storage": {"limit_mb": -1}}',
                     '{"storage": {"build_days": true}}'):
            cfg.write_text(text)
            self.assertIn("nothing was cleaned", self.clean(), text)
            self.assertEqual(len(self.left(rt)), 6, text)

    def test_a_longer_period_is_kept_to(self):
        rt = self.task("a", 90)
        self.config(runtime_days=365, build_days=365)
        self.clean()
        self.assertEqual(len(self.left(rt)), 6)

    def test_a_folder_unpacked_a_minute_ago_is_kept_although_its_files_are_old(self):
        self.put(self.proj / "build/out.bin", 100, days=300)
        self.config(rebuildable=["build"])
        self.clean(now=time.time())
        self.assertTrue((self.proj / "build/out.bin").exists())

    def test_a_folder_with_data_or_a_repository_inside_is_refused(self):
        for name in ("sub/.env", "dev.sqlite", "debug.keystore", "lib/.git", "m.git/HEAD", "server.key", "secrets/prod.json",
                     "local.properties", "id_rsa", ".ssh/id_ed25519"):
            with self.subTest(name):
                f = self.put(self.proj / "build" / name)
                if name == "m.git/HEAD":
                    (f.parent / "objects").mkdir()
                self.config(rebuildable=["build"])
                self.assertIn("build: holds", self.clean())
                self.assertTrue(f.exists())
                shutil.rmtree(self.proj / "build")

    def test_what_could_not_be_deleted_is_logged_and_tried_again(self):
        self.put(self.proj / "build/out.bin")
        self.put(self.proj / "build/locked/f")
        os.chmod(self.proj / "build/locked", 0o500)
        self.config(rebuildable=["build"])
        self.clean()
        trash = self.proj / ".git/v1rus-trash"
        self.assertIn(str(trash), (self.proj / ".claude/reports/clean.log").read_text())
        for d in trash.rglob("locked"):
            os.chmod(d, 0o700)
        self.clean()
        self.assertEqual(list(trash.iterdir()), [])

    def test_survey_lists_ignored_files_by_size(self):
        self.config(limit_mb=1)
        self.put(self.proj / "build/out.bin", 3 * MB)
        out = self.clean("--survey")
        self.assertIn("over", out)
        self.assertIn("build/", out)


class TestHook(CleanCase):
    def hook(self, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith("V1RUS_MISSION")}
        r = subprocess.run([sys.executable, str(CLEAN), "--hook"], input=json.dumps({"cwd": str(self.proj)}),
                           capture_output=True, text=True, env=dict(base, V1RUS_CLEAN_NOW=str(NOW), **env), timeout=30)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout

    def test_cleans_in_the_background_once_a_day_and_says_so_once(self):
        rt = self.task("a", 90)
        self.put(rt / "huge.apk", 150 * MB)
        stamp = self.proj / ".git/v1rus-clean.json"
        self.assertEqual(self.hook(), "")
        end = time.time() + 15
        while not (stamp.exists() and "freed" in stamp.read_text()) and time.time() < end:
            time.sleep(0.05)
        self.assertFalse((rt / "huge.apk").exists())
        again = self.put(rt / "late.apk", 8 * MB)
        self.assertIn("removed 164 MB", json.loads(self.hook())["systemMessage"])
        self.assertEqual(self.hook(), "")
        time.sleep(0.5)
        self.assertTrue(again.exists())                                  # the last run is less than a day old

    def test_a_task_over_the_limit_is_mentioned_once(self):
        self.config(limit_mb=1)
        self.task("big", 90, status="blocked", final="todo")
        self.clean()
        self.assertIn("big takes 14 MB", json.loads(self.hook())["systemMessage"])
        self.clean()
        self.assertEqual(self.hook(), "")

    def test_silent_in_a_mission_session_and_where_v1rus_was_never_used(self):
        self.hook()
        time.sleep(0.5)
        self.assertFalse((self.proj / ".git/v1rus-clean.json").exists())
        self.task("a", 90)
        self.hook(V1RUS_MISSION="a")
        time.sleep(0.5)
        self.assertFalse((self.proj / ".git/v1rus-clean.json").exists())


if __name__ == "__main__":
    unittest.main()
