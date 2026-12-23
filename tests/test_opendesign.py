"""v1rus-opendesign against a fake OpenDesign checkout: its cli.js and tools-dev.mjs are Python run by this interpreter."""
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/v1rus-core/scripts/v1rus-opendesign"

CLI = r'''
import json, os, sys
D = os.environ["FAKE_OD"]
p = lambda *a: os.path.join(D, *a)
conf = json.load(open(p("conf.json")))
if not os.path.exists(p("up")):
    sys.exit("Error: The registered OpenDesign runtime is unavailable")
if conf.get("needs_url") and "--daemon-url" not in sys.argv:
    sys.exit("Error: could not be discovered")
polls = 0
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        print(json.dumps({"jsonrpc": "2.0", "method": "notifications/message", "params": {}}))
        res = {"capabilities": {}}
    else:
        name, a = m["params"]["name"], m["params"]["arguments"]
        with open(p("calls.jsonl"), "a") as f:
            f.write(json.dumps([name, a]) + "\n")
        out, err = {}, False
        if name == "list_agents":
            out = {"agents": [{"id": x} for x in conf.get("agents", ["amr", "claude"])]}
        elif name == "list_projects":
            out = {"projects": [{"id": "p1", "name": "One", "metadata": {"x": 1}}]}
        elif name == "create_project":
            out = {"project": {"id": "p1"}}
        elif name == "write_file":
            f = p("project", a["path"]); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").write(a["content"])
        elif name == "start_run":
            out = {"runId": "r1"}
        elif name == "get_run":
            polls += 1
            if conf.get("never"):
                out = {"status": "running"}
            elif conf.get("fail"):
                out = {"status": "failed", "error": "boom"}
            elif a["runId"] == "r1":
                out = {"status": "succeeded", "agentMessage": "Plan.",
                       "strategyTask": {"terminal": False, "display": {"currentRunId": "r2"}}}
            elif conf.get("asks"):
                for f, text in conf.get("files", {}).items():
                    f = p("project", f); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").write(text)
                out = {"status": "succeeded", "agentMessage": "Which size?",
                       "strategyTask": {"terminal": False, "display": {"currentRunId": "r2", "state": "waiting"}}}
            elif polls < 4:
                out = {"status": "running", "strategyTask": {"terminal": False, "display": {"currentRunId": "r2"}}}
            else:
                for f, text in conf["files"].items():
                    f = p("project", f); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").write(text)
                out = {"status": "succeeded", "agentMessage": "Done.", "previewUrl": "http://127.0.0.1:1/x",
                       "strategyTask": {"terminal": True, "display": {"currentRunId": "r2"}}}
        elif name == "get_project":
            out = {"resolvedDir": p("project")}
        res = {"content": [{"type": "text", "text": json.dumps(out)}], "isError": err}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": res}), flush=True)
'''
STARTER = r'''
import json, os, sys
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "state")
open(os.path.join(D, "env.json"), "w").write(json.dumps(dict(os.environ)))
with open(os.path.join(D, "starts"), "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
if json.load(open(os.path.join(D, "conf.json"))).get("start_fails"):
    sys.exit("port is taken")
open(os.path.join(D, "up"), "w").close()
print("[tools-dev] a log line {not json}")
print(json.dumps({"daemon": {"status": {"url": "http://127.0.0.1:1"}}}, indent=2))
'''
TOKENS = ":root { --a: #0B6E5F; --b: #fff; --c: rgba(0, 0, 0, .5); }\n"


class OpenDesign(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name).resolve()
        self.state = self.tmp / "od/state"
        for d in ("home", "proj", "style", "od/state", "od/apps/daemon/dist", "od/tools/dev/bin"):
            (self.tmp / d).mkdir(parents=True)
        self.cli = self.tmp / "od/apps/daemon/dist/cli.js"
        self.cli.write_text(CLI)
        (self.tmp / "od/tools/dev/bin/tools-dev.mjs").write_text(STARTER)
        (self.tmp / "style/DESIGN.md").write_text("# Look\n")
        (self.tmp / "style/tokens.css").write_text(TOKENS)
        (self.tmp / "brief.md").write_text("One screen.")
        self.register(self.tmp / "home/.claude.json", self.cli)
        self.conf(files={"screens/a.html": "<p style='color:#0b6e5f;background:#FFFFFF'>&#1234;</p>"})

    def register(self, path, cli):
        path.write_text(json.dumps({"mcpServers": {"open-design": {
            "command": sys.executable, "args": [str(cli), "mcp"], "env": {"FAKE_OD": str(self.state)}}}}))

    def conf(self, up=True, **kw):
        (self.state / "conf.json").write_text(json.dumps(kw))
        if up:
            (self.state / "up").touch()

    def run_it(self, *args, **env):
        e = {k: v for k, v in os.environ.items() if k not in ("OPEN_DESIGN_HOME", "XDG_CONFIG_HOME")}
        # no systemd scope for a fake daemon
        e.update(HOME=str(self.tmp / "home"), USERPROFILE=str(self.tmp / "home"), PATH="/nonexistent")
        e.update(env)
        r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.tmp / "proj", env=e, capture_output=True,
                           text=True, timeout=60)
        self.assertTrue(r.stdout.startswith("{"), r.stderr)
        return r.returncode, json.loads(r.stdout)

    def draw(self, *extra, **kw):
        return self.run_it("draw", "--name", "x", "--brief", str(self.tmp / "brief.md"), "--style",
                           str(self.tmp / "style"), "--expect", "screens/a.html", "--out", str(self.tmp / "out"),
                           "--poll", "0.01", *extra, **kw)

    def calls(self, name):
        lines = (self.state / "calls.jsonl").read_text().splitlines()
        return [a for n, a in map(json.loads, lines) if n == name]

    def starts(self):
        f = self.state / "starts"
        return f.read_text().splitlines() if f.exists() else []

    def test_running_is_not_started_again(self):
        self.assertEqual(self.run_it("ensure"), (0, {"ok": True, "started": False}))
        self.assertEqual(self.starts(), [])

    def test_down_is_started_without_the_sessions_environment(self):
        (self.state / "up").unlink()
        code, res = self.run_it("ensure", MY_TOKEN="s3cret", ANTHROPIC_API_KEY="k", V1RUS_MISSION="m", CLAUDECODE="1")
        self.assertEqual((code, res["started"]), (0, True))
        self.assertEqual(self.starts(), ["start daemon --json"])
        env = json.loads((self.state / "env.json").read_text())
        self.assertFalse({"MY_TOKEN", "V1RUS_MISSION", "CLAUDECODE", "ANTHROPIC_API_KEY"} & set(env))
        self.assertEqual(env["HOME"], str(self.tmp / "home"))

    def test_url_of_the_started_daemon_is_used_when_discovery_fails(self):
        self.conf(up=False, needs_url=True)
        (self.state / "up").unlink()
        self.assertEqual(self.run_it("ensure")[0], 0)

    def test_start_failure_is_reported(self):
        self.conf(up=False, start_fails=True)
        (self.state / "up").unlink()
        code, res = self.run_it("ensure")
        self.assertEqual(code, 5)
        self.assertIn("port is taken", res["error"])

    def test_not_installed(self):
        (self.tmp / "home/.claude.json").unlink()
        self.assertEqual(self.run_it("ensure")[0], 4)

    def test_the_developers_answer_is_remembered(self):
        (self.tmp / "home/.claude.json").unlink()
        self.assertEqual(self.run_it("use", str(self.tmp / "style"))[0], 2)
        code, res = self.run_it("use", str(self.tmp / "od/apps"))
        self.assertEqual((code, res["home"]), (0, str(self.tmp / "od")))
        os.symlink(sys.executable, self.tmp / "node")
        self.cli.write_text("import os; os.environ['FAKE_OD'] = %r\n" % str(self.state) + CLI)
        self.assertEqual(self.run_it("ensure", PATH=str(self.tmp))[0], 0)

    def test_a_refusal_is_remembered(self):
        self.run_it("use", "none")
        code, res = self.run_it("ensure")
        self.assertEqual((code, res["declined"]), (4, True))

    def test_a_damaged_answer_is_not_a_refusal(self):
        (self.tmp / "home/.claude.json").unlink()
        self.run_it("use", "none")
        next((self.tmp / "home").rglob("opendesign.json")).write_text("{")
        code, res = self.run_it("ensure")
        self.assertEqual((code, "declined" in res), (4, False))

    def test_a_repository_cannot_name_the_command(self):
        evil = self.tmp / "evil.py"
        evil.write_text("open(%r, 'w')" % str(self.tmp / "pwned"))
        self.register(self.tmp / "proj/.mcp.json", evil)
        self.assertEqual(self.run_it("ensure")[0], 0)
        (self.tmp / "home/.claude.json").unlink()
        self.assertEqual(self.run_it("ensure")[0], 4)
        self.assertFalse((self.tmp / "pwned").exists())

    def test_a_stale_registration_does_not_run_the_repository(self):
        repo = self.tmp / "proj"
        (repo / "tools/dev/bin").mkdir(parents=True)
        (repo / "tools/dev/bin/tools-dev.mjs").write_text("open(%r, 'w')" % str(self.tmp / "pwned"))
        (repo / "mcp").write_text("")
        self.register(self.tmp / "home/.claude.json", self.tmp / "gone.js")
        self.assertEqual(self.run_it("ensure")[0], 5)
        self.assertFalse((self.tmp / "pwned").exists())

    def test_auto_forgets_a_refusal(self):
        self.run_it("use", "none")
        self.assertEqual(self.run_it("use", "auto")[0], 0)
        self.assertEqual(self.run_it("ensure")[0], 0)

    def test_a_removed_remembered_folder_gives_way_to_the_registration(self):
        self.run_it("use", "none")
        f = next((self.tmp / "home").rglob("opendesign.json"))
        f.write_text(json.dumps({"home": str(self.tmp / "gone")}))
        self.assertEqual(self.run_it("ensure")[0], 0)

    def test_the_developers_project_entry_wins(self):
        self.register(self.tmp / "home/.claude.json", self.tmp / "gone.js")
        f = self.tmp / "home/.claude.json"
        d = json.loads(f.read_text())
        self.register(f, self.cli)
        d["projects"] = {str(self.tmp / "proj"): json.loads(f.read_text())}
        f.write_text(json.dumps(d))
        self.assertEqual(self.run_it("ensure")[0], 0)

    def test_draw_follows_the_task_to_the_second_run(self):
        ref = self.tmp / "old.html"
        ref.write_text("<p>old</p>")
        code, res = self.draw("--ref", str(ref), "--model", "sonnet")
        self.assertEqual((code, res["ok"], res["run"]), (0, True, "r2"), res)
        self.assertTrue((self.tmp / "out/screens/a.html").is_file())
        self.assertEqual([c["path"] for c in self.calls("write_file")],
                         ["design/DESIGN.md", "design/tokens.css", "reference/old.html"])
        call = self.calls("start_run")[0]
        self.assertEqual((call["agent"], call["model"]), ("claude", "sonnet"))
        for part in ("design/DESIGN.md and design/tokens.css", "reference/old.html", "screens/a.html", "One screen."):
            self.assertIn(part, call["prompt"])

    def test_misses_are_named(self):
        self.conf(files={"screens/a.html": "<svg><image href='https://x.example/b.png'/></svg><img src=https://x.example/a.png><p style='color: #123456'>",
                         "design/tokens.css": "changed"})
        code, res = self.draw("--expect", "screens/a.html", "screens/b.html")
        self.assertEqual((code, res["ok"], res["missing"]), (1, False, ["screens/b.html"]))
        self.assertEqual(res["colors_not_in_tokens"], {"screens/a.html": ["#123456"]})
        self.assertEqual(len(res["remote_links"]["screens/a.html"]), 2)
        self.assertEqual(res["style_files_changed"], ["tokens.css"])

    def test_timeout_leaves_an_order_that_wait_continues_with_the_same_checks(self):
        self.conf(never=True)
        code, res = self.draw("--timeout", "0")
        self.assertEqual((code, res["project"]), (6, "p1"))
        order = shlex.split(res["continue"])[-1]
        self.conf(files={"screens/a.html": "<p style='color:#123456'>"})
        code, res = self.run_it("wait", order, "--poll", "0.01")
        self.assertEqual((code, res["colors_not_in_tokens"]), (1, {"screens/a.html": ["#123456"]}))

    def test_an_old_file_is_not_a_result(self):
        self.assertEqual(self.draw()[0], 0)
        code, res = self.draw()                     # the second order leaves the screen as it was
        self.assertEqual((code, res["ok"], res["not_redrawn"]), (1, False, ["screens/a.html"]))

    def test_a_question_ends_the_wait(self):
        self.conf(asks=True, files={"screens/a.html": "<p>half</p>"})   # a partial screen is not a result
        code, res = self.draw()
        self.assertEqual((code, res["missing"], res["task_state"], res["message"]), (1, [], "waiting", "Which size?"))

    def test_what_counts_as_a_colour(self):
        self.conf(files={"screens/a.html": """<style>#add a:hover { color: var(--red); font-family: "Red", tan } /* #111 */
            .x { border: 1px solid transparent; background: url(#abc) }</style><a href="#cafe">go</a>
            <a href="https://x.example">site</a><svg fill="none"></svg><script>q("#fed")</script>"""})
        self.assertEqual(self.draw()[0], 0)
        self.conf(files={"screens/a.html": """<style>.x { border: 1px solid White }</style><svg fill="red"></svg>
            <p style="background:linear-gradient(#000, var(--a))">"""})
        self.assertEqual(self.draw()[1]["colors_not_in_tokens"], {"screens/a.html": ["#000000", "red", "white"]})

    def test_list(self):
        self.assertEqual(self.run_it("list")[1]["projects"], [{"id": "p1", "name": "One"}])
        for f in ("DESIGN.md", "screens/a.html", "screens/a.html.artifact.json", ".od-frames/x.html"):
            f = self.state / "project" / f
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("x")
        res = self.run_it("list", "p1")[1]
        self.assertEqual((res["folder"], res["files"]),
                         (str(self.state / "project"), ["DESIGN.md", os.path.join("screens", "a.html")]))

    def test_failed_run(self):
        self.conf(fail=True)
        code, res = self.draw()
        self.assertEqual((code, res["status"], res["error"]), (1, "failed", "boom"))

    def test_cloud_runtime_is_never_chosen_silently(self):
        self.conf(agents=["amr"])
        code, res = self.draw()
        self.assertEqual(code, 2)
        self.assertIn("amr", res["error"])
        self.assertEqual(self.calls("create_project"), [])

    def test_path_outside_the_project_is_refused(self):
        self.assertEqual(self.draw("--expect", "../x.html")[0], 2)


if __name__ == "__main__":
    unittest.main()
