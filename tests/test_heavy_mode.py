"""scripts/heavy-mode.py: heavy shell commands obey the computer's switch `agents-load`, and nothing changes without it."""

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "plugins/v1rus-core/scripts/heavy-mode.py"
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("heavy_mode", str(PATH))
hm = importlib.util.module_from_spec(importlib.util.spec_from_loader("heavy_mode", loader))
loader.exec_module(hm)
H = "agents-load heavy -- "

# the line, in Normal (6 jobs), in Max (16); None: as it is
CASES = [
    ("cargo build -j 8", H + "cargo build -j 6", H + "cargo build -j 16"),
    ("cd x && CI=1 timeout 118 cargo nextest run -j6 2>&1 | tail -5", "cd x && CI=1 " + H + "timeout 118 cargo nextest run -j6 2>&1 | tail -5",
     "cd x && CI=1 " + H + "timeout 118 cargo nextest run -j16 2>&1 | tail -5"),
    ("export CARGO_BUILD_JOBS=8; cargo test -- --test-threads=1", "export CARGO_BUILD_JOBS=6; " + H + "cargo test -- --test-threads=1",
     "export CARGO_BUILD_JOBS=16; " + H + "cargo test -- --test-threads=1"),
    ("time flock /tmp/x-heavy.lock cargo test", "time " + H + "cargo test", "time " + H + "cargo test"),
    ("flock /tmp/x-heavy.lock bash -c 'cargo clippy -j 6'", H + "bash -c '" + H + "cargo clippy -j 6'", H + "bash -c '" + H + "cargo clippy -j 16'"),
    ('out=$(cargo test 2>&1); echo "$(cargo check)" cargo build', "out=$(" + H + 'cargo test 2>&1); echo "$(' + H + 'cargo check)" cargo build',
     "out=$(" + H + 'cargo test 2>&1); echo "$(' + H + 'cargo check)" cargo build'),
    ("(cd a; pnpm --filter x exec vitest run)", "(cd a; " + H + "pnpm --filter x exec vitest run)", "(cd a; " + H + "pnpm --filter x exec vitest run)"),
    ("./gradlew test", H + "./gradlew test", H + "./gradlew test"),
    ("./gradlew check --max-workers 2", H + "./gradlew check --max-workers 2", H + "./gradlew check --max-workers 16"),
    ("python3 -m pytest -n auto", H + "python3 -m pytest -n 6", H + "python3 -m pytest -n 16"),
    ("dotnet test -c Release", H + "dotnet test -c Release", H + "dotnet test -c Release"),
    ("flock /tmp/x-heavy.lock env CARGO_BUILD_JOBS=8 cargo build", H + "env CARGO_BUILD_JOBS=6 cargo build", H + "env CARGO_BUILD_JOBS=16 cargo build"),
    ("RUST_TEST_THREADS=1 cargo test", "RUST_TEST_THREADS=1 " + H + "cargo test", "RUST_TEST_THREADS=1 " + H + "cargo test"),
    ("export RUST_TEST_THREADS=1; cargo test", "export RUST_TEST_THREADS=1; " + H + "cargo test",
     "export RUST_TEST_THREADS=1; " + H + "cargo test"),
    ("timeout 300 bash -c 'cargo test'", H + "timeout 300 bash -c '" + H + "cargo test'", "@same"),
    ("cargo nextest list | xargs -n 1 cargo test", H + "cargo nextest list | xargs -n 1 " + H + "cargo test", "@same"),
    ("go -C back test ./...", H + "go -C back test ./...", H + "go -C back test ./..."),
    ("ctest -V -j 8", H + "ctest -V -j 6", H + "ctest -V -j 16"),
    ('export PATH="$HOME/bin:$PATH"; cargo build', 'export PATH="$HOME/bin:$PATH"; ' + H + "cargo build", "@same"),
    ("yarn jest -w 8", H + "yarn jest -w 6", H + "yarn jest -w 16"),
    (H + "cargo build -j 6", None, H + "cargo build -j 16"),
]
SAME = ["git commit -m 'cargo build -j 6'", "echo cargo build -j 6", "cargo fmt --all", "cargo --version", "command -v cargo", "bash -n x.sh",
        "ssh h 'cargo build -j 6'", "cat > a.sh <<'E'\ncargo build -j 6\nE\nls", "echo 'unclosed; cargo build -j 6", "grep -rn CARGO_BUILD_JOBS=8 .", "docker run -e GOMAXPROCS=4 img", "ls # cargo build -j 6", "./gradlew tasks"]
NO_QUEUE = ["make check", "npm run build", "bash ci.sh", "./ci.sh", "cargo run", "./gradlew :app:run", "pnpm exec vitest --watch",
            "exec 9>/tmp/x-heavy.lock; flock 9; cargo test", "flock -n /tmp/x-heavy.lock cargo test", 'flock "$LOCK" cargo test']

FAKE = """#!/bin/sh
# heavy: one at a time by a lock, as the real one in Normal
case $1 in
jobs) echo $FAKE_JOBS;;
heavy) shift 2; if [ -n "$AGENTS_LOAD_HEAVY" ]; then exec "$@"; fi; export AGENTS_LOAD_HEAVY=1; echo turn >>"$FAKE_LOG"; exec "$@";;
esac
"""


class Rewrite(unittest.TestCase):
    def test_lines(self):
        for line, normal, most in CASES:
            with self.subTest(line):
                self.assertEqual(hm.rewrite(line, 6, True), (normal or line, True))
                self.assertEqual(hm.rewrite(line, 16, False), (normal if most == "@same" else most, True))

    def test_left_alone(self):
        for line in SAME:
            for jobs in (6, 16):
                with self.subTest(line, jobs=jobs):
                    self.assertEqual(hm.rewrite(line, jobs, jobs == 6), (line, False))

    def test_never_waits_for_a_lock_it_may_hold_itself(self):
        for line in NO_QUEUE:
            for jobs in (6, 16):
                with self.subTest(line, jobs=jobs):
                    self.assertEqual(hm.rewrite(line, jobs, jobs == 6), (line, False))
        self.assertEqual(hm.rewrite("flock 9; cargo test -j 6", 16, False), ("flock 9; cargo test -j 16", False))
        for front in ("HOME=/tmp/h ", "export PATH=/usr/bin:/bin; "):      # agents-load would not find itself or its state
            self.assertEqual(hm.rewrite(front + "cargo test -j 6", 16, False), (front + "cargo test -j 16", False))
        self.assertEqual(hm.rewrite("make -j$(nproc)", 6, True), ("make -j6", False))

    def test_checks_of_the_harness_do_not_queue(self):
        self.assertEqual(hm.rewrite("cargo test -j 8 && npx tsc", 6, True, lock=False), ("cargo test -j 6 && npx tsc", False))


class Hook(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.cores = os.cpu_count()
        self.env = {"PATH": "/usr/bin:/bin", "HOME": tmp.name, "FAKE_LOG": str(self.dir / "log")}

    def install(self, jobs):
        fake = self.dir / ".local/bin/agents-load"
        fake.parent.mkdir(parents=True)
        fake.write_text(FAKE)
        fake.chmod(0o755)
        self.env["FAKE_JOBS"] = str(jobs)

    def hook(self, event="PreToolUse", tool="Bash", **data):
        said = subprocess.run([sys.executable, str(PATH)], input=json.dumps({"hook_event_name": event, "tool_name": tool, "tool_input": data}),
                              env=self.env, capture_output=True, text=True)
        self.assertEqual((said.returncode, said.stderr), (0, ""))
        return json.loads(said.stdout)["hookSpecificOutput"] if said.stdout else None

    def test_without_the_switch_nothing_changes(self):
        self.assertIsNone(self.hook(command="cargo build -j 6"))
        self.assertIsNone(self.hook("SessionStart"))

    def test_turned_off(self):
        self.install(1)
        self.env["V1RUS_HEAVY"] = "0"
        self.assertIsNone(self.hook(command="cargo build -j 6"))

    def test_the_other_fields_stay_and_the_limit_allows_for_the_queue(self):
        self.install(1)
        if self.cores == 1:
            self.skipTest("one processor: every mode is Max")
        new = self.hook(command="cargo build", description="d", timeout=1000)["updatedInput"]
        self.assertEqual((new["description"], new["timeout"]), ("d", 600000))
        self.assertNotIn("timeout", self.hook(command="cargo build", run_in_background=True)["updatedInput"])
        self.assertNotIn("permissionDecision", self.hook(command="cargo build"))      # the usual permission rules decide
        self.assertIn("agents-load", self.hook("SessionStart")["additionalContext"])

    def test_the_line_runs_nested_and_keeps_its_code(self):
        self.install(self.cores)
        (self.dir / "cargo").write_text("#!/bin/sh\necho \"cargo $*\"\nexit 7\n")
        (self.dir / "cargo").chmod(0o755)
        self.env["PATH"] = "%s:%s" % (self.dir, self.env["PATH"])
        line = self.hook(command="flock /tmp/x-heavy.lock bash -c 'cargo test -j 2'")["updatedInput"]["command"]
        r = subprocess.run(["bash", "-c", line], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual((r.returncode, r.stdout), (7, "cargo test -j %d\n" % self.cores), line + r.stderr)
        self.assertEqual((self.dir / "log").read_text(), "turn\n")


if __name__ == "__main__":
    unittest.main()
