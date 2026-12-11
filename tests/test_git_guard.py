"""git-guard.py: reads the command as a shell would and checks the repository it targets."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "plugins" / "v1rus-core" / "hooks" / "git-guard.py"


def repo(path, branch):
    path.mkdir()
    run = lambda *a: subprocess.run(["git", "-C", str(path)] + list(a), check=True, capture_output=True)
    run("init", "-q", "-b", branch)
    run("config", "user.email", "t@example.com")
    run("config", "user.name", "t")
    (path / "main.py").write_text("x\n")
    run("add", "-A")
    run("commit", "-q", "-m", "init")
    return path


class GitGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.main = repo(root / "on-main", "main")           # session repo on a protected branch
        self.feat = repo(root / "on-feature", "feature/x")   # another repo on a work branch

    def tearDown(self):
        self.tmp.cleanup()

    def hook(self, command, cwd=None):
        env = {k: v for k, v in os.environ.items() if k not in ("V1RUS_ALLOW_PROTECTED_BRANCH", "CLAUDE_PROJECT_DIR")}
        event = {"tool_name": "Bash", "cwd": str(cwd or self.main), "tool_input": {"command": command}}
        return subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True,
                              text=True, env=env, timeout=30)

    def blocked(self, command, cwd=None):
        r = self.hook(command, cwd)
        self.assertEqual(r.returncode, 2, "not blocked: %r" % command)
        return r.stderr

    def allowed(self, command, cwd=None):
        r = self.hook(command, cwd)
        self.assertEqual(r.returncode, 0, "blocked: %r\n%s" % (command, r.stderr))

    # ---- rule 4: the repository and branch the command targets
    def test_commit_on_main_is_blocked(self):
        self.blocked('git commit -m "x"')
        self.blocked("FOO=1 git commit -m x")
        self.blocked("timeout 30 git push origin main")

    def test_the_target_repo_decides_not_the_session(self):
        self.allowed('cd %s && git commit -m "x"' % self.feat)
        self.allowed('git -C %s commit -m "x"' % self.feat)
        self.allowed('git -C %s push -u origin feature/x' % self.feat)
        self.blocked('cd %s && git commit -m "x"' % self.main, cwd=self.feat)
        self.blocked('git -C %s push' % self.main, cwd=self.feat)
        self.blocked('cd ../on-main && git commit -m "x"', cwd=self.feat)

    def test_a_branch_switch_earlier_in_the_command_counts(self):
        self.allowed('git checkout -b fix/y && git commit -m "x"')
        self.allowed("git switch -c fix/y && git push -u origin fix/y")
        subprocess.run(["git", "-C", str(self.feat), "branch", "main"], check=True)
        self.blocked('git checkout main && git commit -m "x"', cwd=self.feat)
        self.allowed('git checkout no-such-branch; git commit -m "x"', cwd=self.feat)   # a failed switch stays put
        self.blocked('git checkout -- main.py && git commit -m "x"')
        self.blocked('git checkout main.py && git commit -m "x"')

    # ---- text is data
    def test_words_inside_heredocs_and_quotes_are_not_commands(self):
        self.allowed("cat >> notes.md <<'EOF'\nnever git commit or git push --no-verify on main; no sudo\nEOF")
        self.allowed('echo "sudo is blocked; never git push --force"')
        self.allowed("python3 - <<'EOF'\nprint('git push --force')\nEOF")
        self.allowed('git commit -m "docs: drop --no-verify from the guide"', cwd=self.feat)
        self.allowed("ls 2>&1 | grep -c x; true")

    def test_commands_run_through_a_shell_are_still_checked(self):
        self.blocked('bash -c "sudo ls"')
        self.blocked("sh -lc 'git commit -m x'")
        self.blocked("bash <<'EOF'\nsudo ls\nEOF")
        self.blocked('eval "git commit -m x"')
        self.blocked("echo $(sudo id)")

    # ---- rules 1-3 still hold
    def test_root_escalation(self):
        for cmd in ("sudo ls", "ls && sudo rm -rf x", "(sudo ls)", "env FOO=1 sudo ls", "doas ls"):
            self.blocked(cmd, cwd=self.feat)

    def test_hook_bypass(self):
        for cmd in ('git commit --no-verify -m "x"', 'git commit -nm "x"', "git -c core.hooksPath=/dev/null commit -m x",
                    "git -c commit.gpgsign=false commit -m x", "git push --no-verify"):
            self.blocked(cmd, cwd=self.feat)
        self.allowed("git push -n origin feature/x", cwd=self.feat)   # push -n is --dry-run

    def test_force_push(self):
        for cmd in ("git push --force", "git push -f origin feature/x", "git push -uf origin feature/x"):
            self.blocked(cmd, cwd=self.feat)
        self.allowed("git push --force-with-lease origin feature/x", cwd=self.feat)

    def test_escape_hatch(self):
        env = dict(os.environ, V1RUS_ALLOW_PROTECTED_BRANCH="1")
        event = {"tool_name": "Bash", "cwd": str(self.main), "tool_input": {"command": 'git commit -m "x"'}}
        r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)


SECRETS_HOOK = HOOK.parent / "secrets-guard.py"


def secrets_bash(command):
    event = {"tool_name": "Bash", "tool_input": {"command": command}}
    return subprocess.run([sys.executable, str(SECRETS_HOOK)], input=json.dumps(event), capture_output=True,
                          text=True, timeout=30)


class SecretsGuardTest(unittest.TestCase):
    """The testbed instance state (resolved secrets, --var values, raw logs) is closed to file tools."""

    def hook(self, tool, path, key="file_path"):
        event = {"tool_name": tool, "tool_input": {key: path}}
        return subprocess.run([sys.executable, str(SECRETS_HOOK)], input=json.dumps(event), capture_output=True,
                              text=True, timeout=30)

    def test_testbed_instance_files_are_blocked(self):
        inst = "/p/.claude/testbeds/.instances/chat-1a2b3c4d/"
        for tool in ("Read", "Edit", "Write"):
            for rel in ("secrets.json", "instance.json", "logs/backend.log", "logs", "compose.env", ".tmp-x1y2",
                        "lock.json", "data/../secrets.json", "data/backend/../../compose.env"):
                with self.subTest(tool=tool, path=rel):
                    r = self.hook(tool, inst + rel)
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertIn("BLOCKED", r.stderr)
        r = self.hook("Read", "C:\\p\\.claude\\testbeds\\.instances\\chat-1a2b3c4d\\secrets.json")
        self.assertEqual(r.returncode, 2, r.stderr)

    def test_testbed_outputs_and_templates_stay_open(self):
        for path in ("/p/.claude/testbeds/runs/20261211-120000-abcdef/result.json",
                     "/p/.claude/testbeds/runs/20261211-120000-abcdef/report.md",
                     "/p/.claude/testbeds/chat/testbed.json",
                     "/p/.claude/testbeds/.instances/chat-1a2b3c4d/data/backend/chat.db"):
            with self.subTest(path=path):
                r = self.hook("Read", path)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_searches_of_the_instance_directory_are_blocked(self):
        for tool in ("Grep", "Glob"):
            for path in ("/p/.claude/testbeds/.instances", "/p/.claude/testbeds/.instances/",
                         "/p/.claude/testbeds/.instances/chat-1a2b3c4d", ".claude/testbeds/.instances/chat-1a2b3c4d/logs",
                         "/p/.claude/testbeds/.instances/chat-1a2b3c4d/data/.."):
                with self.subTest(tool=tool, path=path):
                    self.assertEqual(self.hook(tool, path, key="path").returncode, 2)
            for path in ("/p/.claude/testbeds/.instances/chat-1a2b3c4d/data/backend", "/p/.claude/testbeds/runs", "/p"):
                with self.subTest(tool=tool, path=path):
                    self.assertEqual(self.hook(tool, path, key="path").returncode, 0)

    def test_bash_reads_of_instance_state_are_blocked(self):
        blocked = ["cat .claude/testbeds/.instances/chat-1a2b3c4d/secrets.json",
                   "cat .claude/testbeds/.instances/*/compose.env",
                   "grep -r token .claude/testbeds/.instances",
                   "ls /p/.claude/testbeds/.instances/chat-1a2b3c4d",
                   "tail -f '.claude/testbeds/.instances/chat-1a2b3c4d/logs/backend.log'",
                   "cat .claude/testbeds/.instances/chat-1a2b3c4d/data/../instance.json",
                   "cd .claude/testbeds && cat .instances/chat-1a2b3c4d/lock.json"]
        for command in blocked:
            with self.subTest(command=command):
                r = secrets_bash(command)
                self.assertEqual(r.returncode, 2, r.stderr)
        allowed = ["sqlite3 .claude/testbeds/.instances/chat-1a2b3c4d/data/backend/chat.db 'select 1'",
                   "ls .claude/testbeds/.instances/chat-1a2b3c4d/data/",
                   "cat .claude/testbeds/runs/20261211-120000-abcdef/report.md",
                   "python3 plugins/v1rus-core/scripts/v1rus-testbed status",
                   "python3 plugins/v1rus-core/scripts/v1rus-testbed down --all --project /tmp/proj"]
        for command in allowed:
            with self.subTest(command=command):
                r = secrets_bash(command)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_hooks_json_wires_the_guard_for_grep_and_glob(self):
        hooks = json.loads((SECRETS_HOOK.parent / "hooks.json").read_text())["hooks"]["PreToolUse"]
        matchers = [set(e.get("matcher", "").split("|")) for e in hooks
                    if any("secrets-guard.py" in h.get("command", "") for h in e["hooks"])]
        self.assertEqual(len(matchers), 1)
        self.assertLessEqual({"Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "Grep", "Glob", "Bash"},
                             matchers[0])

    def test_bash_slash_glob_and_recursive_forms_are_blocked(self):
        blocked = ["cat .claude/testbeds/.instances//chat-1a2b3c4d/secrets.json",
                   "cat .claude/testbeds/.instances//chat-1a2b3c4d//compose.env",
                   "cat .claude/testbeds/.inst*/chat-1a2b3c4d/secrets.json",
                   "ls .claude/testbeds/.*",
                   "cd .claude/testbeds && cat .i*/chat-1a2b3c4d/compose.env",
                   "grep -r token .claude", "grep -rn token .claude/testbeds/", "egrep -R tok /p/.claude",
                   "grep --recursive tok .claude/testbeds", "rg token .claude", "rg -uu token .claude/testbeds",
                   "find .claude -type f -exec cat {} +", "find .claude/testbeds -name '*.json' | xargs cat",
                   "cd /p && grep -ril token .claude"]
        for command in blocked:
            with self.subTest(command=command):
                r = secrets_bash(command)
                self.assertEqual(r.returncode, 2, r.stderr)
        allowed = ["ls .claude/testbeds/.instances//chat-1a2b3c4d/data/",
                   "grep -r --exclude-dir=.instances token .claude",
                   "rg -g '!.instances' token .claude", "grep -r token src", "grep -rn foo .claude/skills",
                   "find .claude -name '*.md'", "rg token plugins", "grep token .claude/settings.json",
                   "ls -a .idea", "ls .claude/testbeds/chat"]
        for command in allowed:
            with self.subTest(command=command):
                r = secrets_bash(command)
                self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
