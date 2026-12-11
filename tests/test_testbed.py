"""Tests for plugins/v1rus-core/scripts/v1rus-testbed against the demo in tests/testbed_demo/.

The demo is copied into a temporary project per test; nothing is written to this repository's
.claude/. Timing thresholds and subprocess timeouts are multiplied by V1RUS_TESTBED_TEST_SLOW
(default 1) for slow machines; the runner itself never reads it.
"""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
RUNNER = ROOT / "plugins" / "v1rus-core" / "scripts" / "v1rus-testbed"
DEMO = ROOT / "tests" / "testbed_demo"
SLOW = float(os.environ.get("V1RUS_TESTBED_TEST_SLOW", "1"))
SECRET = 'tb-Secret/with+chars="q"\\end-0123'


def load_runner():
    loader = importlib.machinery.SourceFileLoader("v1rus_testbed", str(RUNNER))
    spec = importlib.util.spec_from_loader("v1rus_testbed", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


tb = load_runner()


class DemoProject:
    """A temporary project with the demo copied in, a python3 shim on PATH and a CLI wrapper."""

    def __init__(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="v1rus-testbed-")
        base = Path(self._tmp.name)
        self.root = base / "proj"
        self.bin = base / "bin"
        self.testbeds = self.root / ".claude" / "testbeds"
        self.testbeds.mkdir(parents=True)
        self.bin.mkdir()
        (self.root / "scratch").mkdir()
        shutil.copytree(str(DEMO / "service"), str(self.root / "service"))
        shutil.copytree(str(DEMO / "compose"), str(self.root / "compose"))
        for t in sorted((DEMO / "testbeds").iterdir()):
            shutil.copytree(str(t), str(self.testbeds / t.name))
        os.symlink(sys.executable, str(self.bin / "python3"))

    def env(self, **extra):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("V1RUS_TESTBED_") or k == "V1RUS_TESTBED_TEST_SLOW"}
        env["PATH"] = "%s%s%s" % (self.bin, os.pathsep, env.get("PATH", ""))
        env["CHAT_SECRET"] = SECRET
        for k, v in extra.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = v
        return env

    def cli(self, *args, timeout=60, env=None):
        cmd = [sys.executable, str(RUNNER)] + [str(a) for a in args] + ["--project", str(self.root)]
        return subprocess.run(cmd, cwd=str(self.root), env=env or self.env(), capture_output=True, text=True,
                              timeout=timeout * SLOW, stdin=subprocess.DEVNULL)

    def validate(self, name):
        """`validate` in this process (no subprocess needed: it starts nothing) -> CompletedProcess."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = tb.main(["validate", name, "--project", str(self.root)])
        return subprocess.CompletedProcess(["validate", name], rc, out.getvalue(), err.getvalue())

    # ---- template variants (temporary copy only)

    def template_file(self, name):
        return self.testbeds / name / "testbed.json"

    def template(self, name):
        return json.loads(self.template_file(name).read_text(encoding="utf-8"))

    def edit_template(self, name, fn):
        data = self.template(name)
        fn(data)
        self.template_file(name).write_text(json.dumps(data, indent=2), encoding="utf-8")

    def write_scenario(self, name, rel, obj):
        p = self.testbeds / name / "scenarios" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, indent=2) if not isinstance(obj, str) else obj, encoding="utf-8")
        return p

    # ---- state

    @property
    def instances_dir(self):
        return self.testbeds / ".instances"

    def instances(self):
        if not self.instances_dir.is_dir():
            return []
        return sorted(p.name for p in self.instances_dir.iterdir() if p.is_dir() and not p.name.startswith("."))

    def instance(self, iid):
        return json.loads((self.instances_dir / iid / "instance.json").read_text(encoding="utf-8"))

    def kill_leftovers(self):
        """Kill any process group still recorded, only after its (pid, start) pair matches."""
        for iid in self.instances():
            try:
                data = self.instance(iid)
            except (OSError, ValueError):
                continue
            for rec in (data.get("components") or {}).values():
                pg = rec.get("pgid")
                if pg and tb.proc_start(pg) == rec.get("start"):
                    try:
                        os.killpg(pg, signal.SIGKILL)
                    except OSError:
                        pass

    def cleanup(self):
        try:
            if self.instances():          # most tests leave none: skip the subprocess then
                self.cli("down", "--all", timeout=60)
        finally:
            self.kill_leftovers()
            self._tmp.cleanup()


class TestbedCase(unittest.TestCase):
    def setUp(self):
        self._signals = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
        self.p = DemoProject()

    def tearDown(self):
        for s, h in self._signals.items():
            signal.signal(s, h)
        self.p.cleanup()
        self.assertFalse((ROOT / ".claude" / "testbeds").exists(), "tests must not write the repo's .claude/testbeds")

    def assertGroupDead(self, pgid, start):
        """A recorded (pid, start) pair no longer names a live process (a reused pid does not count)."""
        deadline = time.monotonic() + 3 * SLOW
        while time.monotonic() < deadline:
            if tb.proc_start(pgid) != start:
                return
            time.sleep(0.05)
        self.fail("process %s (start %s) is still alive" % (pgid, start))


class TestValidate(TestbedCase):
    def test_demo_templates_are_valid(self):
        for name in ("chat", "chat-never-ready", "chat-external", "chat-compose"):
            with self.subTest(name=name):
                r = self.p.validate(name)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(r.stdout.splitlines()[0], "OK")

    def test_invalid_templates_and_scenarios(self):
        def comp(d):
            return d["components"]["backend"]

        cases = [
            ("schema", lambda d: d.update(schema=2), "chat/testbed.json: schema: written for a newer runner"),
            ("type", lambda d: comp(d).update(type="robot"), "components.backend.type: unknown component type"),
            ("cycle", lambda d: (comp(d).update(links=["other"]),
                                 d["components"].update(other={"type": "tool", "source": {"external": {"urls": {}}},
                                                               "links": ["backend"]})), "link cycle"),
            ("literal host", lambda d: comp(d).update(env={"API": "https://example.test/api"}), "literal host 'example.test'"),
            ("var outside urls", lambda d: comp(d).update(env={"A": "${var:X}"}), "allowed only in source.external.urls"),
            ("reserved name", lambda d: d.update(name="runs"), "name: 'runs' is reserved"),
            ("bad port ref", lambda d: comp(d).update(env={"P": "${port:backend.nope}"}), "has no http surface or port named 'nope'"),
            ("root outside", lambda d: comp(d)["surfaces"]["fs"].update(root="../.."), "root leaves the project directory"),
            ("capture in seed", lambda d: d["roles"]["alice"]["seed"][0].update(capture={"x": "status"}),
             "capture is not allowed in a seed"),
        ]
        for label, fn, want in cases:
            with self.subTest(case=label):
                p = DemoProject()
                try:
                    p.edit_template("chat", fn)
                    r = p.validate("chat")
                    self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
                    self.assertIn(want, r.stdout)
                finally:
                    p.cleanup()

    def test_invalid_scenarios(self):
        api = {"component": "backend", "surface": "api", "request": {"method": "GET", "path": "/health"}}
        cases = [
            ("single quotes", {"component": "backend", "surface": "sh", "shell": True, "run": "echo '${x}'"},
             "inside single quotes"),
            ("sql placeholder", {"component": "backend", "surface": "db", "expect": {"query": "select ${x}", "equals": 1}},
             "SQL text must not contain"),
            ("secret path", {"component": "backend", "surface": "fs", "path": "config/.env.local", "read": True},
             "protected path pattern"),
            ("unknown surface", {"component": "backend", "surface": "nope", "request": {"path": "/"}},
             "unknown surface 'nope'"),
            ("wrong action", {"component": "backend", "surface": "api", "run": ["ls"]}, "steps.0.run: not valid for a http step"),
            ("include outside", {"include": "../outside.json", "as": "alice"}, "inside scenarios/common/"),
            ("undefined var", dict(api, request={"method": "GET", "path": "/${nope}"}), "undefined variable ${nope}"),
        ]
        for label, step, want in cases:
            with self.subTest(case=label):
                p = DemoProject()
                try:
                    p.write_scenario("chat", "x/bad.json", {"schema": 1, "id": "bad", "testbed": "chat",
                                                            "vars": {"x": "1"}, "steps": [step]})
                    r = p.validate("chat")
                    self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
                    self.assertIn(want, r.stdout)
                    self.assertIn(".claude/testbeds/chat/scenarios/x/bad.json: ", r.stdout)
                finally:
                    p.cleanup()

    def test_lane_capture_conflict_and_cover_format(self):
        post = {"surface": "api", "request": {"method": "GET", "path": "/health"}, "capture": {"same": "status"}}
        self.p.write_scenario("chat", "x/lanes.json", {
            "schema": 1, "id": "lanes", "testbed": "chat", "covers": ["ac3"],
            "steps": [{"parallel": {"alice": [post], "bob": [post]}}]})
        r = self.p.validate("chat")
        self.assertEqual(r.returncode, 4)
        self.assertIn("capture 'same' is also captured in lane 'alice'", r.stdout)
        self.assertIn("covers.0: 'ac3' does not look like an acceptance criterion id", r.stdout)

    def test_env_in_argv_is_a_warning(self):
        self.p.edit_template("chat", lambda d: d["components"]["backend"]["source"]["process"]["cmd"]
                             .extend(["--token", "${env:TOKEN}"]))
        r = self.p.validate("chat")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("warning: ", r.stdout)
        self.assertIn("visible in ps", r.stdout)


class TestSubstitution(unittest.TestCase):
    def scope(self, **vars_):
        return tb.Scope(tb.STEP_NS, vars=vars_, run={"id": "R1", "attempt": 1, "uid": "u1"},
                        cli_vars={"HOST": "${env:HOME}"}, redactor=tb.Redactor())

    def test_whole_placeholder_keeps_type_and_embedded_concatenates(self):
        s = self.scope(n=3, obj={"a": 1})
        self.assertEqual(tb.subst("${n}", s), 3)
        self.assertEqual(tb.subst("${obj}", s), {"a": 1})
        self.assertEqual(tb.subst("n=${n} r=${run.id}", s), "n=3 r=R1")

    def test_escape_and_single_pass(self):
        s = self.scope(cap="${run.id}")
        self.assertEqual(tb.subst("$${x}", s), "${x}")
        self.assertEqual(tb.subst("${cap}", s), "${run.id}")
        self.assertEqual(tb.subst("${var:HOST}", s), "${env:HOME}")

    def test_template_scope_rejects_step_namespaces(self):
        s = tb.Scope(tb.TEMPLATE_NS)
        with self.assertRaises(tb.SubstError):
            tb.subst("${run.id}", s)

    def test_undefined_and_unverified(self):
        s = tb.Scope(tb.STEP_NS, vars={}, unverified={"x": "native step"})
        with self.assertRaises(tb.Undefined):
            tb.subst("${nope}", s)
        with self.assertRaises(tb.UnverifiedDep):
            tb.subst("${x}", s)

    def test_cli_argv_splits_before_substitution(self):
        s = self.scope(x="a b; rm -rf /")
        self.assertEqual(tb.cli_argv("echo ${x}", s), ["echo", "a b; rm -rf /"])

    def test_shell_scheme_passes_values_through_env(self):
        s = self.scope(x="$(id)")
        cmd, env = tb.shell_cmd("echo ${x}", s)
        self.assertEqual(cmd, 'echo "$V1RUS_ARG_1"')
        self.assertEqual(env, {"V1RUS_ARG_1": "$(id)"})
        cmd, _ = tb.shell_cmd('echo "pre ${x} post"', s)
        self.assertEqual(cmd, 'echo "pre $V1RUS_ARG_1 post"')
        with self.assertRaises(tb.SubstError):
            tb.shell_cmd("echo '${x}'", s)

    def test_shell_payloads_stay_literal(self):
        out_dir = tempfile.mkdtemp()
        try:
            for payload in ("$(id)", "`id`", "'; touch pwned; '", '" ; touch pwned ; "', "a'b\"c", "$HOME"):
                cmd, env = tb.shell_cmd("printf '%s\\n' ${x} > out.txt", self.scope(x=payload))
                subprocess.run(["/bin/sh", "-c", cmd], cwd=out_dir, env=dict(env, PATH=os.environ["PATH"]), check=True)
                with open(os.path.join(out_dir, "out.txt")) as f:
                    self.assertEqual(f.read(), payload + "\n")
                self.assertFalse(os.path.exists(os.path.join(out_dir, "pwned")))
        finally:
            shutil.rmtree(out_dir)


class TestRedaction(unittest.TestCase):
    def test_encoded_forms(self):
        r = tb.Redactor()
        r.add(SECRET, "CHAT_SECRET")
        import base64
        import urllib.parse
        forms = [SECRET, base64.b64encode(SECRET.encode()).decode(), base64.urlsafe_b64encode(SECRET.encode()).decode().rstrip("="),
                 urllib.parse.quote(SECRET, safe=""), urllib.parse.quote_plus(SECRET), json.dumps(SECRET)[1:-1]]
        for f in forms:
            with self.subTest(form=f):
                out = r.redact("x %s y" % f)
                self.assertNotIn(f, out)
                self.assertIn("[REDACTED:CHAT_SECRET]", out)

    def test_short_values_warn(self):
        r = tb.Redactor()
        r.add("abc", "SHORT")
        self.assertEqual(r.redact("abc"), "abc")
        self.assertTrue(any("SHORT" in w for w in r.warnings))

    def test_tail_redacts_before_the_cut(self):
        r = tb.Redactor()
        r.add(SECRET, "S")
        n = 1000
        half = len(SECRET) // 2
        data = ("a" * 5000 + SECRET + "b" * (n - (len(SECRET) - half))).encode()
        out = r.tail(data, n)
        self.assertNotIn(SECRET[half:half + 8], out)
        self.assertIn("[REDACTED:S]", out)

    def test_invalid_utf8_around_secret(self):
        r = tb.Redactor()
        r.add(SECRET, "S")
        out = r.redact(b"\xff\xfe" + SECRET.encode() + b"\xc3")
        self.assertNotIn(SECRET, out)

    def test_sensitive_headers_masked(self):
        h = tb.mask_headers({"Authorization": "Bearer x", "Accept": "a/b"})
        self.assertEqual(h["Authorization"], "[MASKED]")
        self.assertEqual(h["Accept"], "a/b")


class TestLifecycle(TestbedCase):
    def up(self, name="chat", *extra, env=None):
        r = self.p.cli("up", name, *extra, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        iid = r.stdout.strip()
        self.assertRegex(iid, r"^%s-[0-9a-f]{8}$" % name)
        return iid

    def test_up_status_down(self):
        iid = self.up("chat", "--label", "one")
        data = self.p.instance(iid)
        port = data["ports"]["backend.api"]
        rec = data["components"]["backend"]
        self.assertEqual(data["state"], "up")
        self.assertTrue(data["kept"])
        self.assertEqual(rec["surfaces"]["api"], {"driver": "builtin", "handles": None})
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            pass
        idir = self.p.instances_dir / iid
        self.assertEqual(os.stat(str(idir)).st_mode & 0o777, 0o700)
        for f in ("instance.json", "secrets.json"):
            self.assertEqual(os.stat(str(idir / f)).st_mode & 0o777, 0o600)
        self.assertNotIn(SECRET, (idir / "instance.json").read_text())
        log = (idir / "logs" / "backend.log").read_text()
        self.assertIn("POST /users", log)            # role seeds ran
        st = self.p.cli("status")
        self.assertEqual(st.returncode, 0)
        self.assertIn("%s  testbed chat  label one  kept yes" % iid, st.stdout)
        self.assertIn("backend  process  pid %d  alive  ports api=%d" % (rec["pgid"], port), st.stdout)
        dn = self.p.cli("down", "--label", "one")
        self.assertEqual(dn.returncode, 0, dn.stderr)
        self.assertEqual(dn.stdout.strip(), "removed %s" % iid)
        self.assertGroupDead(rec["pgid"], rec["start"])
        self.assertEqual(self.p.instances(), [])
        self.assertEqual(self.p.cli("down", iid).returncode, 4)

    def test_two_instances_side_by_side(self):
        a, b = self.up(), self.up()
        self.assertNotEqual(a, b)
        da, db = self.p.instance(a), self.p.instance(b)
        self.assertNotEqual(da["ports"]["backend.api"], db["ports"]["backend.api"])
        self.assertNotEqual(da["components"]["backend"]["pgid"], db["components"]["backend"]["pgid"])
        r = self.p.cli("down", "--all")
        self.assertEqual(sorted(r.stdout.split()), sorted(["removed", "removed", a, b]))

    def test_child_env_is_minimal_and_marked(self):
        iid = self.up(env=self.p.env(RUNNER_ONLY_MARKER="leak"))
        port = self.p.instance(iid)["ports"]["backend.api"]
        status, _, body = tb.http_call("http://127.0.0.1:%d" % port, "GET", "/env-keys")
        keys = set(json.loads(body)["keys"])
        self.assertNotIn("RUNNER_ONLY_MARKER", keys)
        self.assertIn("V1RUS_TESTBED_INSTANCE", keys)
        self.assertTrue(keys <= set(tb.BASE_ENV_KEYS) | {"PYTHONUNBUFFERED", "V1RUS_TESTBED_INSTANCE", "CHAT_SECRET"},
                        keys)
        pgid = self.p.instance(iid)["components"]["backend"]["pgid"]
        self.assertTrue(tb.group_has_marker(pgid, iid))

    def test_never_ready_fails_fast_and_cleans_up(self):
        t0 = time.monotonic()
        r = self.p.cli("up", "chat-never-ready")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertLess(time.monotonic() - t0, 3 * SLOW + 1)
        self.assertIn("component backend, stage ready", r.stderr)
        self.assertIn("log tail (backend)", r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertEqual(self.p.instances(), [])

    def test_missing_secret(self):
        r = self.p.cli("up", "chat", env=self.p.env(CHAT_SECRET=None))
        self.assertEqual(r.returncode, 2)
        self.assertIn("missing secret: CHAT_SECRET", r.stderr)
        self.assertEqual(self.p.instances(), [])

    def test_external_source(self):
        port = tb.probe_port()
        svc = subprocess.Popen([sys.executable, str(self.p.root / "service" / "chat.py"), "--port", str(port),
                                "--db", str(self.p.root / "scratch" / "ext.db")],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            iid = self.up("chat-external", env=self.p.env(CHAT_URL="http://127.0.0.1:%d" % port))
            self.assertEqual(self.p.instance(iid)["components"]["chat"]["urls"]["api"], "http://127.0.0.1:%d" % port)
            st = self.p.cli("status", iid)
            self.assertIn("[REDACTED:CHAT_URL]", st.stdout)       # values read through ${env:} are redacted
            self.assertEqual(self.p.cli("down", iid).returncode, 0)
            self.assertIsNone(svc.poll(), "down must leave an external service alone")
        finally:
            os.killpg(svc.pid, signal.SIGKILL)
            svc.wait()

    def test_windows_refuses_up_and_run(self):
        old = tb.WINDOWS
        tb.WINDOWS = True
        err = io.StringIO()
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                self.assertEqual(tb.main(["up", "chat", "--project", str(self.p.root)]), 2)
                self.assertEqual(tb.main(["run", "chat", "--project", str(self.p.root)]), 2)
                self.assertEqual(tb.main(["validate", "chat", "--project", str(self.p.root)]), 0)
        finally:
            tb.WINDOWS = old
        self.assertIn("not supported on Windows yet", err.getvalue())


class TestProcesses(TestbedCase):
    def test_proc_start_is_stable_and_differs_per_process(self):
        a = tb.proc_start(os.getpid())
        self.assertIsNotNone(a)
        self.assertEqual(a, tb.proc_start(os.getpid()))
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
        try:
            self.assertIsNotNone(tb.proc_start(p.pid))
        finally:
            p.kill()
            p.wait()

    def test_wrong_start_time_is_never_signalled(self):
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
        try:
            rec = {"pgid": p.pid, "start": "not-the-start"}
            self.assertFalse(tb.may_signal(rec, "x-00000000"))
            tb.stop_group(rec, "x-00000000", 0.2)
            self.assertIsNone(p.poll())
        finally:
            p.kill()
            p.wait()

    def test_locked_instance_refuses_down(self):
        r = self.p.cli("up", "chat")
        iid = r.stdout.strip()
        inst = tb.Instance(tb.Locations(str(self.p.root)), iid)
        lock = inst.lock()
        self.assertTrue(lock.acquire(command="test holder"))
        try:
            d = self.p.cli("down", iid)
            self.assertEqual(d.returncode, 2)
            self.assertIn("is locked by pid %d (test holder)" % os.getpid(), d.stderr)
        finally:
            lock.release()
        self.assertEqual(self.p.cli("down", iid).returncode, 0)

    def test_orphan_reaped_kept_survives(self):
        kept = self.p.cli("up", "chat").stdout.strip()
        orphan = self.p.cli("up", "chat").stdout.strip()
        path = self.p.instances_dir / orphan / "instance.json"
        data = json.loads(path.read_text())
        data.update(kept=False, owner={"pid": 999999999, "start": 1})
        path.write_text(json.dumps(data))
        rec = data["components"]["backend"]
        r = self.p.cli("down", "--orphans")
        self.assertEqual(r.returncode, 0)
        self.assertIn("removed orphan %s" % orphan, r.stdout)
        self.assertEqual(self.p.instances(), [kept])
        self.assertGroupDead(rec["pgid"], rec["start"])

    def test_newer_instance_schema(self):
        iid = self.p.cli("up", "chat").stdout.strip()
        path = self.p.instances_dir / iid / "instance.json"
        data = json.loads(path.read_text())
        data["schema"] = 2
        path.write_text(json.dumps(data))
        self.assertIn("(newer runner)", self.p.cli("status").stdout)
        d = self.p.cli("down", iid)
        self.assertEqual(d.returncode, 2)
        self.assertIn("created by a newer runner", d.stderr)
        data["schema"] = 1
        path.write_text(json.dumps(data))


class TestPorts(TestbedCase):
    def test_concurrent_allocation_never_overlaps(self):
        import threading
        loc = tb.Locations(str(self.p.root))
        loc.ensure_instances()
        reg = tb.PortRegistry(loc)
        got = {}

        def worker(i):
            iid = "w%d-0000000%d" % (i, i)
            os.makedirs(os.path.join(loc.instances, iid), exist_ok=True)
            got[i] = reg.allocate(iid, ["c.s%d" % k for k in range(10)])

        ts = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        ports = list(got[0].values()) + list(got[1].values())
        self.assertEqual(len(ports), len(set(ports)))


    def in_process_up(self, ports):
        """`up chat` in this process with probe_port patched to hand out `ports` first."""
        real = tb.probe_port
        queue = list(ports)
        out, err = io.StringIO(), io.StringIO()
        env = self.p.env()
        with mock.patch.dict(os.environ, {"PATH": env["PATH"], "CHAT_SECRET": SECRET}), \
                mock.patch.object(tb, "probe_port", lambda: queue.pop(0) if queue else real()), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = tb.main(["up", "chat", "--project", str(self.p.root)])
        return rc, out.getvalue(), err.getvalue()

    def test_port_conflict_is_retried_once(self):
        held = []
        for _ in range(2):
            s = socket.socket()
            s.bind(("127.0.0.1", 0))
            s.listen(1)
            held.append(s)
        try:
            busy = [s.getsockname()[1] for s in held]
            rc, out, err = self.in_process_up(busy[:1])
            self.assertEqual(rc, 0, err)
            iid = out.strip()
            self.assertNotIn(self.p.instance(iid)["ports"]["backend.api"], busy)
            self.p.cli("down", iid)
            rc, out, err = self.in_process_up(busy)       # the retry hits the second busy port
            self.assertEqual(rc, 2, out + err)
            self.assertIn("component backend, stage ready", err)
            self.assertEqual(self.p.instances(), [])
        finally:
            for s in held:
                s.close()


class TestVerdicts(unittest.TestCase):
    def test_scenario_priority_retry_and_exit(self):
        self.assertEqual(tb.scenario_verdict(["pass", "unverified", "error", "fail", "not reached"]), "fail")
        self.assertEqual(tb.scenario_verdict(["pass", "unverified", "error"]), "error")
        self.assertEqual(tb.scenario_verdict(["pass", "unverified", "not reached"]), "unverified")
        self.assertEqual(tb.scenario_verdict([]), "pass")
        self.assertEqual(tb.combine_retry("fail", "pass"), ("pass", True, ""))
        self.assertEqual(tb.combine_retry("fail", "unverified"), ("unverified", True, ""))
        self.assertEqual(tb.combine_retry("fail", "fail"), ("fail", False, ""))
        self.assertEqual(tb.combine_retry("fail", "error"), ("fail", False, "retry errored"))
        self.assertEqual(tb.run_exit(["fail", "error"], testbed_error=True, interrupted=True), 1)
        self.assertEqual(tb.run_exit(["error", "unverified"]), 2)
        self.assertEqual(tb.run_exit(["pass"], testbed_error=True), 2)
        self.assertEqual(tb.run_exit(["pass"], interrupted=True), 2)
        self.assertEqual(tb.run_exit(["pass", "unverified"]), 3)
        self.assertEqual(tb.run_exit(["pass"]), 0)


class RunCase(TestbedCase):
    def run_tb(self, *args, name="chat", env=None, timeout=60):
        r = self.p.cli("run", name, *args, env=env, timeout=timeout)
        lines = r.stdout.splitlines()
        result = None
        if len(lines) == 3:
            result = json.loads(Path(lines[1]).read_text(encoding="utf-8"))
        return r, result

    def steps(self, result, scenario=None, attempt=0):
        s = next(x for x in result["scenarios"] if scenario in (None, x["id"]))
        return {st["name"]: st for st in s["attempts"][attempt]["steps"]}

    def scenario(self, rel, steps, **extra):
        sid = Path(rel).stem
        obj = {"schema": 1, "id": sid, "testbed": extra.pop("testbed", "chat"), "steps": steps}
        obj.update(extra)
        self.p.write_scenario(obj["testbed"], rel, obj)
        return sid


class TestRunCli(RunCase):
    def test_demo_pass_scenarios(self):
        for sid in ("two-actors", "parallel-send", "include-two-roles", "kill-restart", "invariant-5xx-expected"):
            with self.subTest(scenario=sid):
                r, res = self.run_tb("--scenario", sid)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(res["verdict"], "PASS")
                self.assertEqual(len(r.stdout.splitlines()), 3)
                self.assertTrue(r.stdout.startswith("PASS (exit 0)"))
                attempt = Path(res["paths"]["run"]) / sid / "attempt-1"
                self.assertEqual(sorted(p.name for p in attempt.iterdir()), ["steps.jsonl"])  # passed: step log only
        self.assertEqual(self.p.instances(), [])           # temporary instances are torn down
        self.assertEqual((self.p.testbeds / "runs" / ".gitignore").read_text(), "*\n")

    def test_step_names_for_includes_and_lanes(self):
        r, res = self.run_tb("--scenario", "parallel-send")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        names = list(self.steps(res))
        self.assertEqual(sorted(names), sorted(["setup.1/login.1", "setup.2/login.1", "step.1.alice.1",
                                                "step.1.bob.1", "step.2", "step.3"]))

    def test_negative_demo_verdicts(self):
        r, res = self.run_tb("--scenario", "product-failure")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        st = self.steps(res)
        self.assertEqual(st["step.3"]["verdict"], "fail")
        self.assertIn("equals: expected 0, got 1", st["step.3"]["reason"])
        run = Path(res["paths"]["run"])
        self.assertTrue((run / st["step.3"]["evidence"][0]).is_file())
        self.assertTrue((run / "product-failure/attempt-1/steps/setup.1__login.1/http.json").is_file())
        self.assertTrue((run / "product-failure/attempt-1/logs/backend.log").is_file())
        report = Path(res["paths"]["report"]).read_text()
        self.assertIn("step `step.3` (steps): **fail** — equals: expected 0, got 1", report)

        r, res = self.run_tb("--scenario", "killed-call")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.steps(res)["step.2"]["reason"], "component killed by this scenario")

        r, res = self.run_tb("--scenario", "unverified")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        st = self.steps(res)
        self.assertEqual([st["step.%d" % i]["verdict"] for i in (1, 2, 3)], ["unverified"] * 3)
        self.assertEqual(st["step.1"]["reason"], "judgement")
        self.assertEqual(st["step.2"]["reason"], "no driver")
        self.assertIn("${x} comes from an unverified step", st["step.3"]["reason"])

        r, res = self.run_tb("--scenario", "capability")
        self.assertEqual(r.returncode, 3)
        reasons = [s["reason"] for s in self.steps(res).values()]
        self.assertEqual(reasons, ["capability missing: network", "capability missing: clock",
                                   "capability missing: gui.tap", "capability missing: gui.wait"])
        manifest = json.loads((Path(res["paths"]["run"]) / "manifest.json").read_text())
        self.assertIn("gui.tap", manifest["surfaces"]["backend.web"]["missing"])
        self.assertEqual(manifest["surfaces"]["backend.api"]["missing"], [])

    def test_selection_and_invalid_runs(self):
        r, _ = self.run_tb("--scenario", "nope")
        self.assertEqual(r.returncode, 4)
        self.assertIn("unknown scenario: nope", r.stderr)
        r, _ = self.run_tb("--tags", "no-such-tag")
        self.assertEqual(r.returncode, 4)
        self.scenario("x/bad.json", [{"component": "backend", "surface": "nope"}])
        r, _ = self.run_tb()
        self.assertEqual(r.returncode, 4)
        self.assertIn("unknown surface 'nope'", r.stderr)
        self.assertFalse((self.p.testbeds / "runs").exists())
        self.assertEqual(self.p.instances(), [])

    def test_keep_out_and_instance_reuse(self):
        out = self.p.root / "out"
        r, res = self.run_tb("--scenario", "include-two-roles", "--keep", "--label", "k", "--out", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((out / "result.json").is_file() and (out / "report.md").is_file())
        iid = res["instance"]
        self.assertEqual(self.p.instances(), [iid])
        data = self.p.instance(iid)
        self.assertTrue(data["kept"])
        self.assertEqual(data["runs"], 1)
        r, res = self.run_tb("--instance", iid, "--scenario", "two-actors")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(res["instance"], iid)
        self.assertEqual(self.p.instance(iid)["runs"], 2)
        self.assertEqual(self.p.instances(), [iid])        # a reused instance stays up
        r, _ = self.run_tb("--instance", "chat-00000000", "--scenario", "two-actors")
        self.assertEqual(r.returncode, 4)

    def test_testbed_failure_inside_run(self):
        self.scenario("smoke.json", [{"component": "backend", "surface": "api",
                                      "request": {"method": "GET", "path": "/health"}}], testbed="chat-never-ready")
        r, res = self.run_tb(name="chat-never-ready")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(res["testbed_error"]["component"], "backend")
        self.assertEqual(res["testbed_error"]["stage"], "ready")
        self.assertTrue((Path(res["paths"]["run"]) / res["testbed_error"]["log"]).is_file())
        self.assertEqual(res["scenarios"][0]["verdict"], "not reached")
        self.assertEqual(self.p.instances(), [])

    def test_external_kill_is_unverified(self):
        port = tb.probe_port()
        svc = subprocess.Popen([sys.executable, str(self.p.root / "service" / "chat.py"), "--port", str(port),
                                "--db", str(self.p.root / "scratch" / "ext.db")],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            r, res = self.run_tb(name="chat-external", env=self.p.env(CHAT_URL="http://127.0.0.1:%d" % port))
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            st = self.steps(res)
            self.assertEqual(st["step.1"]["verdict"], "pass")
            self.assertEqual(st["step.2"]["reason"], "capability missing: kill")
            self.assertIsNone(svc.poll())
        finally:
            os.killpg(svc.pid, signal.SIGKILL)
            svc.wait()

    def test_secret_capture_never_reaches_evidence(self):
        r, res = self.run_tb("--scenario", "product-failure")
        self.assertEqual(r.returncode, 1)
        body = (Path(res["paths"]["run"]) / "product-failure/attempt-1/steps/setup.1__login.1/http.json").read_text()
        self.assertIn("[REDACTED:capture:token]", body)
        auth = (Path(res["paths"]["run"]) / "product-failure/attempt-1/steps/step.1/http.json").read_text()
        self.assertIn('"Authorization": "[MASKED]"', auth)


class TestSurfaces(RunCase):
    def test_cli_argv_shell_stdin_capture_and_timeout(self):
        sh = {"component": "backend", "surface": "sh"}
        self.scenario("x/cli.json", [
            dict(sh, run="echo ${x}", expect={"stdout_contains": "a b; rm"}, capture={"out": "stdout"}),
            dict(sh, shell=True, run="printf '%s\\n' ${y} > payload.txt; test ! -e pwned", expect={"exit": 0}),
            dict(sh, run=["cat"], stdin="in ${out}", expect={"stdout_regex": "^in a b"},
                 capture={"word": {"stdout_regex": "in (\\w+)"}}),
            dict(sh, run=["sh", "-c", "echo $V1RUS_TESTBED_INSTANCE; exit 3"], expect={"exit": 3},
                 capture={"iid": "stdout"}),
            {"component": "backend", "surface": "fs", "path": "w.txt", "write": "${word}/${iid}"},
            dict(sh, run=["no-such-command-v1rus"]),
        ], vars={"x": "a b; rm -rf /tmp/nothing", "y": "default"})
        r, res = self.run_tb("--scenario", "cli", "--var", "y='; touch pwned; '")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        st = self.steps(res)
        self.assertEqual([st["step.%d" % i]["verdict"] for i in range(1, 7)], ["pass"] * 5 + ["error"])
        self.assertIn("cannot run no-such-command-v1rus", st["step.6"]["reason"])
        self.assertEqual((self.p.root / "scratch" / "payload.txt").read_text(), "'; touch pwned; '\n")
        self.assertFalse((self.p.root / "scratch" / "pwned").exists())

        self.scenario("x/slow.json", [{"component": "backend", "surface": "sh", "timeout": "300ms",
                                       "run": ["sh", "-c", "sleep 30 & echo $! > gc.pid; sleep 30"]}])
        t0 = time.monotonic()
        r, res = self.run_tb("--scenario", "slow")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertLess(time.monotonic() - t0, 15 * SLOW)
        self.assertIn("timed out after 300ms", self.steps(res)["step.1"]["reason"])
        gc = int((self.p.root / "scratch" / "gc.pid").read_text())
        deadline = time.monotonic() + 3 * SLOW
        while tb.pid_alive(gc) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertFalse(tb.pid_alive(gc), "the grandchild of a timed-out cli step must be killed")

    def test_files_round_trip_and_containment(self):
        fs = {"component": "backend", "surface": "scratch"}
        self.scenario("x/files.json", [
            dict(fs, path="d/e/ü.txt", write="héllo ${x}"),
            dict(fs, path="d/e/ü.txt", read=True, expect={"contains": "héllo", "equals": "héllo 1"},
                 capture={"c": "content"}),
            dict(fs, path="d/e/missing.txt", expect={"exists": False}),
            {"component": "backend", "surface": "fs", "path": "copy.txt", "write": "${c}"},
            {"component": "backend", "surface": "fs", "path": "copy.txt", "expect": {"equals": "héllo 1"}},
        ], vars={"x": "1"})
        r, res = self.run_tb("--scenario", "files")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.p.root / "scratch" / "d" / "e" / "ü.txt").read_text(encoding="utf-8"), "héllo 1")

        os.symlink("/etc/hostname", str(self.p.root / "scratch" / "out-link"))
        (self.p.root / "scratch" / "real.txt").write_text("inside")
        os.symlink("real.txt", str(self.p.root / "scratch" / "in-link"))
        cases = {"traversal": "../escape.txt", "env": "." + "env", "git": "sub/.git/HEAD", "out-link": "out-link",
                 "in-link": "in-link"}
        for label, path in cases.items():
            with self.subTest(case=label):
                sid = self.scenario("x/f-%s.json" % label, [dict(fs, path="${p}", write="x")], vars={"p": path})
                r, res = self.run_tb("--scenario", sid)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertEqual(self.steps(res)["step.1"]["verdict"], "error")
        self.assertFalse((self.p.root / "escape.txt").exists())
        self.assertFalse((self.p.root / "scratch" / ("." + "env")).exists())
        self.assertEqual((self.p.root / "scratch" / "real.txt").read_text(), "inside")

        self.p.edit_template("chat", lambda d: d["components"]["backend"]["surfaces"].update(
            up={"type": "files", "root": "${dir:backend}/.."}))
        sid = self.scenario("x/f-secrets.json", [{"component": "backend", "surface": "up", "path": "${p}",
                                                 "read": True}], vars={"p": "../" + "secrets" + ".json"})
        r, res = self.run_tb("--scenario", sid)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(self.steps(res)["step.1"]["verdict"], "error")

    def test_logs_wait_present_and_deferred_absent(self):
        api = {"component": "backend", "surface": "api", "request": {"method": "GET", "path": "/warn"},
               "expect": {"status": 200}}
        logs = {"component": "backend", "surface": "logs"}
        self.scenario("x/logs-ok.json", [
            api, dict(logs, wait={"regex": "FATAL: disk", "timeout": "2s"}),
            dict(logs, expect={"present": "GET /warn", "absent": "Traceback"})])
        self.scenario("x/logs-absent.json", [dict(logs, expect={"absent": "FATAL"}), api])
        r, res = self.run_tb("--scenario", "logs-ok")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r, res = self.run_tb("--scenario", "logs-absent")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        st = self.steps(res)
        self.assertEqual(st["step.1"]["verdict"], "fail")
        self.assertIn("absent: /FATAL/ appeared", st["step.1"]["reason"])
        self.assertEqual(st["step.2"]["verdict"], "pass")

    def test_sql_exec_query_capture_and_uri(self):
        db = {"component": "backend", "surface": "db"}
        evil = "'; drop table messages; --"
        self.p.edit_template("chat", lambda d: d["components"]["backend"]["surfaces"].update(
            odd={"type": "sql", "path": "${dir:backend}/a?mode=rwc#x%41.db"},
            nodb={"type": "sql", "path": "${dir:backend}/b?mode=rwc.db"}))
        self.scenario("x/sql.json", [
            dict(db, exec={"sql": "insert into messages (author, text) values (:a, :t)", "params": {"a": "x", "t": evil}}),
            dict(db, expect={"query": "select id, text from messages where text = ?", "params": ["${t}"],
                             "rows": [{"text": evil}]}, capture={"mid": "0.id"}),
            dict(db, expect={"query": "select text from messages where id = :id", "params": {"id": "${mid}"},
                             "equals": evil}),
            dict(db, expect={"query": "select * from messages where id = 999", "empty": True}),
            dict(db, expect={"query": "select * from messages", "count": 1}),
            {"component": "backend", "surface": "sh",
             "run": ["python3", "-c", "import sqlite3, sys; sqlite3.connect(sys.argv[1]).execute('create table t (x)')",
                     "${dir:backend}/a?mode=rwc#x%41.db"]},
            {"component": "backend", "surface": "odd", "expect": {"query": "select count(*) from t", "equals": 0}},
            {"component": "backend", "surface": "nodb", "expect": {"query": "select 1", "equals": 1}},
        ], vars={"t": evil})
        r, res = self.run_tb("--scenario", "sql", "--keep")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        st = self.steps(res)
        self.assertEqual([st["step.%d" % i]["verdict"] for i in range(1, 9)], ["pass"] * 7 + ["error"])
        self.assertIn("database file not found", st["step.8"]["reason"])
        data_dir = self.p.instances_dir / res["instance"] / "data" / "backend"
        self.assertFalse((data_dir / "b?mode=rwc.db").exists())
        self.assertTrue((data_dir / "a?mode=rwc#x%41.db").exists())


class TestConditions(RunCase):
    def test_kill_restart_changes_identity_and_sigkill(self):
        self.scenario("x/kr.json", [
            {"kill": "backend", "signal": "SIGKILL"},
            {"restart": "backend"},
            {"component": "backend", "surface": "api", "request": {"method": "GET", "path": "/health"},
             "expect": {"status": 200}}])
        r, res = self.run_tb("--scenario", "kr", "--keep")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.steps(res)["step.1"]["reason"], "SIGKILL sent to backend")
        rec = self.p.instance(res["instance"])["components"]["backend"]
        self.assertEqual(rec["state"], "up")
        self.assertEqual(tb.proc_start(rec["pgid"]), rec["start"])

    def test_failing_lane_stops_itself_and_the_scenario(self):
        ok = {"surface": "api", "request": {"method": "GET", "path": "/health"}, "expect": {"status": 200}}
        bad = dict(ok, expect={"status": 418})
        self.scenario("x/lanes.json", [{"parallel": {"alice": [bad, ok], "bob": [ok, ok]}},
                                         dict(ok, component="backend")])
        r, res = self.run_tb("--scenario", "lanes")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        st = self.steps(res)
        self.assertEqual(st["step.1.alice.1"]["verdict"], "fail")
        self.assertEqual(st["step.1.alice.2"]["verdict"], "not reached")
        self.assertEqual([st["step.1.bob.1"]["verdict"], st["step.1.bob.2"]["verdict"]], ["pass", "pass"])
        self.assertEqual(st["step.2"]["verdict"], "not reached")


HEALTH = {"component": "backend", "surface": "api", "request": {"method": "GET", "path": "/health"},
          "expect": {"status": 200}}


def manifest_of(res):
    return json.loads((Path(res["paths"]["run"]) / "manifest.json").read_text(encoding="utf-8"))


class TestResetRetry(RunCase):
    LOGIN = {"actor": "alice", "surface": "api", "request": {"method": "POST", "path": "/login",
             "json": {"name": "${actor.name}", "password": "${actor.password}"}}, "expect": {"status": 200},
             "capture": {"tok": "json:token"}}

    @staticmethod
    def count(n):
        return {"component": "backend", "surface": "db", "expect": {"query": "select count(*) from messages", "equals": n}}

    def test_reset_wipes_data_reruns_seeds_and_revives_a_killed_component(self):
        send = {"actor": "alice", "surface": "api", "request": {"method": "POST", "path": "/messages",
                "headers": {"Authorization": "Bearer ${tok}"}, "json": {"text": "x"}}, "expect": {"status": 201}}
        self.scenario("x/r1.json", [self.LOGIN, send, self.count(1)])
        self.scenario("x/r2.json", [self.LOGIN, self.count(0), {"kill": "backend", "grace": "200ms"}])
        self.scenario("x/r3.json", [HEALTH])
        r, res = self.run_tb("--scenario", "r1", "--scenario", "r2", "--scenario", "r3")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        resets = manifest_of(res)["resets"]
        self.assertEqual([x["before"] for x in resets], ["r2", "r3"])     # none before the first, none after the last
        self.assertEqual(resets[0]["trace"], ["stop backend", "wipe backend", "start backend", "seed backend"])

    def test_flaky_retry_and_ledger(self):
        r, res = self.run_tb("--scenario", "flaky-once")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = res["scenarios"][0]
        self.assertEqual((s["verdict"], s["flaky"]), ("pass", True))
        self.assertEqual([a["verdict"] for a in s["attempts"]], ["fail", "pass"])
        ledger = self.p.testbeds / "runs" / "flaky.json"
        entries = json.loads(ledger.read_text())["entries"]
        self.assertEqual(len(entries), 1)
        self.assertEqual({k: entries[0][k] for k in ("scenario", "testbed", "run_id", "reason")},
                         {"scenario": "flaky-once", "testbed": "chat", "run_id": res["run_id"],
                          "reason": "exit: expected 0, got 1"})
        r, res = self.run_tb("--scenario", "flaky-once")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("marked flaky in 1 earlier run", Path(res["paths"]["report"]).read_text())
        self.assertEqual(len(json.loads(ledger.read_text())["entries"]), 2)

    def test_fail_is_retried_error_is_not(self):
        r, res = self.run_tb("--scenario", "product-failure")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        s = res["scenarios"][0]
        self.assertEqual(([a["verdict"] for a in s["attempts"]], s["flaky"]), (["fail", "fail"], False))
        self.scenario("x/err.json", [{"component": "backend", "surface": "sh", "run": ["no-such-command-v1rus"]}])
        r, res = self.run_tb("--scenario", "err")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(len(res["scenarios"][0]["attempts"]), 1)

    def test_reset_failure_ends_the_run(self):
        self.scenario("x/f1.json", [{"component": "backend", "surface": "scratch", "path": "refuse-restart",
                                     "write": "1"}])
        self.scenario("x/f2.json", [HEALTH])
        r, res = self.run_tb("--scenario", "f1", "--scenario", "f2")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        te = res["testbed_error"]
        self.assertEqual((te["during"], te["component"], te["stage"]), ("reset", "backend", "ready"))
        self.assertEqual([s["verdict"] for s in res["scenarios"]], ["pass", "not reached"])
        self.assertIn("during a reset", Path(res["paths"]["report"]).read_text())
        self.assertEqual(self.p.instances(), [])

    def test_reused_instance_resets_before_its_second_run(self):
        r = self.p.cli("up", "chat")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        iid = r.stdout.strip()
        for n in (1, 2):    # two-actors counts one message: it passes twice only with a reset in between
            r, res = self.run_tb("--instance", iid, "--scenario", "two-actors")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual([x["before"] for x in manifest_of(res)["resets"]], [] if n == 1 else ["two-actors"])

    def test_ledger_appends_are_atomic(self):
        script = ("import importlib.machinery, importlib.util, sys\n"
                  "loader = importlib.machinery.SourceFileLoader('tb', sys.argv[1])\n"
                  "spec = importlib.util.spec_from_loader('tb', loader)\n"
                  "m = importlib.util.module_from_spec(spec)\n"
                  "loader.exec_module(m)\n"
                  "led = m.FlakyLedger(sys.argv[2])\n"
                  "for i in range(20):\n"
                  "    led.append({'scenario': 's', 'testbed': 't', 'run_id': sys.argv[3] + str(i)})\n")
        runs = str(self.p.root / "runs")
        procs = [subprocess.Popen([sys.executable, "-c", script, str(RUNNER), runs, tag]) for tag in "ab"]
        for p in procs:
            self.assertEqual(p.wait(timeout=60 * SLOW), 0)
        entries = tb.FlakyLedger(runs).entries()
        self.assertEqual(len(entries), 40)
        self.assertEqual(len({e["run_id"] for e in entries}), 40)


class TestInvariants(RunCase):
    def test_demo_invariants(self):
        r, res = self.run_tb("--scenario", "invariant-5xx", "--scenario", "invariant-5xx-expected",
                             "--scenario", "invariant-log")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        by = {s["id"]: s for s in res["scenarios"]}
        self.assertEqual({k: v["verdict"] for k, v in by.items()},
                         {"invariant-5xx": "fail", "invariant-5xx-expected": "pass", "invariant-log": "pass"})
        self.assertEqual(self.steps(res, "invariant-5xx")["step.1"]["reason"], "invariant: 5xx (status 500)")
        log_suspects = [s for s in res["suspects"] if s["scenario"] == "invariant-log"]
        self.assertEqual(len(log_suspects), 1)
        self.assertIn("FATAL: disk", log_suspects[0]["line"])
        self.assertEqual(log_suspects[0]["step"], "step.1")
        self.assertIn("FATAL: disk", Path(res["paths"]["report"]).read_text())

    def test_fail_mode_polling_and_switches(self):
        self.p.edit_template("chat", lambda d: d["components"]["backend"]["invariants"].update(log_errors_fail=True))
        r, res = self.run_tb("--scenario", "invariant-log")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertTrue(self.steps(res)["step.1"]["reason"].startswith("invariant: log error in backend: FATAL"))
        api = {"component": "backend", "surface": "api"}
        self.scenario("x/poll.json", [
            dict(api, request={"method": "GET", "path": "/flappy"}, expect={"status": 200}, wait="3s"),
            dict(api, request={"method": "GET", "path": "/boom"}, invariants=False)])
        r, res = self.run_tb("--scenario", "poll")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        self.p.edit_template("chat", lambda d: d["components"]["backend"]["invariants"].update(enabled=False))
        r, res = self.run_tb("--scenario", "invariant-5xx")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_5xx_in_a_role_seed_fails_up(self):
        self.p.edit_template("chat", lambda d: d["roles"]["alice"]["seed"].append(
            {"surface": "api", "request": {"method": "GET", "path": "/boom"}}))
        r = self.p.cli("up", "chat")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("stage seed", r.stderr)
        self.assertIn("invariant: 5xx", r.stderr)
        self.assertEqual(self.p.instances(), [])

    def test_settle_only_when_the_log_grew(self):
        self.p.edit_template("chat", lambda d: d["components"]["backend"]["invariants"].update(settle="500ms"))
        quiet = {"component": "backend", "surface": "scratch", "path": "q.txt", "write": "x"}
        self.scenario("x/quiet.json", [quiet] * 20 + [HEALTH])
        r, res = self.run_tb("--scenario", "quiet")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertLess(manifest_of(res)["timings"]["scenarios"]["quiet"], 2 * SLOW)
        lines = (Path(res["paths"]["run"]) / "quiet" / "attempt-1" / "steps.jsonl").read_text().splitlines()
        durations = {json.loads(l)["name"]: json.loads(l)["duration_ms"] for l in lines}
        # the health check logged one full line: it waits for one quiet poll, not the 500 ms bound
        self.assertLess(durations["step.21"], 400 * SLOW)
        self.assertLess(max(durations["step.%d" % i] for i in range(1, 21)), 400)

    def test_parallel_hits_go_to_the_join(self):
        warn = {"surface": "api", "request": {"method": "GET", "path": "/warn"}, "expect": {"status": 200}}
        ok = {"surface": "api", "request": {"method": "GET", "path": "/health"}, "expect": {"status": 200}}
        self.scenario("x/plog.json", [{"parallel": {"alice": [warn], "bob": [ok]}}])
        r, res = self.run_tb("--scenario", "plog")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        st = self.steps(res)
        self.assertEqual(st["step.1.alice.1"]["suspects"], [])
        self.assertIn("FATAL: disk", st["step.1.join"]["suspects"][0])
        self.assertEqual(res["suspects"][0]["step"], "step.1.join")


class TestInterrupt(RunCase):
    LONG = [{"component": "backend", "surface": "logs", "wait": {"regex": "never-appears", "timeout": "60s"}}, HEALTH]

    def start(self, *scenarios):
        cmd = [sys.executable, str(RUNNER), "run", "chat", "--project", str(self.p.root)]
        for s in scenarios:
            cmd += ["--scenario", s]
        proc = subprocess.Popen(cmd, cwd=str(self.p.root), env=self.p.env(), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True)
        deadline = time.monotonic() + 30 * SLOW
        while time.monotonic() < deadline:
            if list(self.p.testbeds.glob("runs/*/long/attempt-1")) and self.p.instances():
                rec = self.p.instance(self.p.instances()[0])["components"]["backend"]
                time.sleep(0.3)
                return proc, rec
            time.sleep(0.05)
        proc.kill()
        proc.communicate()
        self.fail("the run never reached the long scenario")

    def finish(self, proc, *signals):
        t0 = time.monotonic()
        for s in signals:
            proc.send_signal(s)
            time.sleep(0.05)
        out, err = proc.communicate(timeout=30 * SLOW)
        elapsed = time.monotonic() - t0
        lines = out.splitlines()
        self.assertEqual(len(lines), 3, out + err)
        return proc.returncode, json.loads(Path(lines[1]).read_text()), elapsed

    def test_sigint_during_a_wait(self):
        self.scenario("x/long.json", self.LONG)
        proc, rec = self.start("long")
        code, res, elapsed = self.finish(proc, signal.SIGINT)
        self.assertEqual(code, 2)
        self.assertLess(elapsed, 5 * SLOW)
        self.assertTrue(res["interrupted"])
        st = self.steps(res)
        self.assertEqual((st["step.1"]["verdict"], st["step.1"]["reason"]), ("error", "interrupted"))
        self.assertEqual(st["step.2"]["verdict"], "not reached")
        self.assertGroupDead(rec["pgid"], rec["start"])
        self.assertEqual(self.p.instances(), [])

    def test_repeated_signals_and_sigterm(self):
        self.scenario("x/long.json", self.LONG)
        proc, rec = self.start("long")
        code, res, _ = self.finish(proc, signal.SIGTERM, signal.SIGINT, signal.SIGINT)
        self.assertEqual(code, 2)
        self.assertTrue(res["interrupted"])
        self.assertGroupDead(rec["pgid"], rec["start"])
        self.assertEqual(self.p.instances(), [])

    def test_an_earlier_failure_keeps_exit_1(self):
        self.scenario("x/long.json", self.LONG)
        self.scenario("x/a-fail.json", [dict(HEALTH, expect={"status": 418})])
        proc, _ = self.start("a-fail", "long")
        code, res, _ = self.finish(proc, signal.SIGINT)
        self.assertEqual(code, 1)
        self.assertEqual([s["verdict"] for s in res["scenarios"]], ["fail", "error"])

    def test_late_signals_keep_exit_2(self):
        self.scenario("x/long.json", self.LONG)
        proc, rec = self.start("long")
        proc.send_signal(signal.SIGTERM)
        deadline = time.monotonic() + 30 * SLOW
        while proc.poll() is None and time.monotonic() < deadline:
            proc.send_signal(signal.SIGINT)              # a user holding Ctrl-C
            time.sleep(0.002)
        out, err = proc.communicate(timeout=30 * SLOW)
        self.assertEqual(len(out.splitlines()), 3, out + err)     # the outputs are complete either way
        self.assertGroupDead(rec["pgid"], rec["start"])
        self.assertEqual(self.p.instances(), [])
        self.assertEqual(proc.returncode, 2, "late SIGINT killed the runner (exit %s); stderr:\n%s"
                         % (proc.returncode, err))

    # INT SIGINT during `parallel` -> exit 2, every lane's current step interrupted
    def test_sigint_during_parallel(self):
        wait = {"surface": "logs", "wait": {"regex": "never-appears", "timeout": "60s"}}
        self.scenario("x/long.json", [{"parallel": {"alice": [wait], "bob": [wait]}}, HEALTH])
        proc, rec = self.start("long")
        code, res, elapsed = self.finish(proc, signal.SIGINT)
        self.assertEqual(code, 2)
        self.assertLess(elapsed, 5 * SLOW)
        self.assertTrue(res["interrupted"])
        st = self.steps(res)
        for lane in ("alice", "bob"):
            self.assertEqual((st["step.1.%s.1" % lane]["verdict"], st["step.1.%s.1" % lane]["reason"]),
                             ("error", "interrupted"))
        self.assertEqual(st["step.2"]["verdict"], "not reached")
        self.assertGroupDead(rec["pgid"], rec["start"])
        self.assertEqual(self.p.instances(), [])


class TestRetention(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_cap_truncates_text_and_deletes_binary(self):
        ev = tb.Evidence(str(self.d), tb.Redactor())
        a = ev.attempt_dir("s", 1)
        Path(ev.step_dir(a, "step.1"), "http.json").write_bytes(b"x" * 200000)
        shot = self.d / "shot.png"
        shot.write_bytes(b"\x89PNG" + b"\0" * 100000)
        rel = ev.adopt(a, "step.1", str(shot), "binary")
        Path(a, "steps.jsonl").write_text("{}\n" * 10)
        summary = ev.enforce_cap(50000)
        self.assertEqual(summary["deleted"], [rel])
        self.assertFalse((self.d / rel).exists())
        self.assertEqual(summary["truncated"], ["s/attempt-1/steps/step.1/http.json"])
        body = (self.d / "s/attempt-1/steps/step.1/http.json").read_text()
        self.assertTrue(body.startswith("xxx") and "truncated by the evidence cap" in body)
        self.assertEqual(Path(a, "steps.jsonl").read_text(), "{}\n" * 10)
        self.assertLessEqual(summary["total_bytes"], 50000)

    def test_adopt_redacts_text_and_keeps_binary(self):
        r = tb.Redactor()
        r.add("supersecret-value", "S")
        ev = tb.Evidence(str(self.d), r)
        a = ev.attempt_dir("s", 1)
        for name, kind in (("out.txt", "text"), ("dump.bin", "binary")):
            (self.d / name).write_bytes(b"pre supersecret-value post")
            rel = ev.adopt(a, "step.1", str(self.d / name), kind)
            data = (self.d / rel).read_bytes()
            if kind == "text":
                self.assertEqual(data, b"pre [REDACTED:S] post")
            else:
                self.assertEqual(data, b"pre supersecret-value post")

    def test_prune_keeps_newest_and_held_runs(self):
        runs = self.d / "runs"
        names = ["20260101-00000%d-aaaaaa" % i for i in range(6)]
        for n in names:
            (runs / n).mkdir(parents=True)
        (runs / "flaky.json").write_text("{}")
        (runs / names[1] / "run.lock").write_text("")              # stale: nobody holds it
        held = tb.Lock(str(runs / names[0] / "run.lock"))
        self.assertTrue(held.acquire())
        try:
            removed = tb.prune_runs(str(runs), 3, current=names[5])
        finally:
            held.release()
        self.assertEqual(removed, names[1:4])
        self.assertEqual(sorted(p.name for p in runs.iterdir()), sorted([names[0], names[4], names[5], "flaky.json"]))


class TestRunRetention(RunCase):
    def test_keep_runs_flag_and_env(self):
        old = self.p.testbeds / "runs" / "20200101-000000-abcdef"
        old.mkdir(parents=True)
        r, res = self.run_tb("--scenario", "invariant-5xx-expected", "--keep-runs", "1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(old.exists())
        self.assertTrue(Path(res["paths"]["result"]).is_file())
        r, _ = self.run_tb("--scenario", "invariant-5xx-expected", env=self.p.env(V1RUS_TESTBED_KEEP_RUNS="zero"))
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)

    def test_evidence_cap_from_env(self):
        self.scenario("x/big.json", [{"component": "backend", "surface": "api",
                                      "request": {"method": "GET", "path": "/bytes", "query": {"n": 100000}},
                                      "expect": {"status": 418}}])
        r, res = self.run_tb("--scenario", "big", env=self.p.env(V1RUS_TESTBED_MAX_EVIDENCE_MB="0.01"))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        ev = manifest_of(res)["evidence"]
        self.assertEqual(ev["cap_bytes"], int(0.01 * 1024 * 1024))
        self.assertTrue(ev["truncated"])


FAKE_DOCKER = '''#!%(python)s
import json, os, sys, time
args = sys.argv[1:]
state = os.environ["DOCKER_FAKE_STATE"]
env_file = args[args.index("--env-file") + 1] if "--env-file" in args else None
with open(os.environ["DOCKER_FAKE_LOG"], "a") as f:
    f.write(json.dumps({"argv": args, "env": sorted(os.environ), "cwd": os.getcwd(),
                        "env_file": open(env_file).read() if env_file and os.path.exists(env_file) else None}) + "\\n")
sub = args[args.index("--env-file") + 2:] if env_file else args[1:]
cmd = sub[0] if sub else ""
def get():
    try:
        return open(state).read().strip()
    except OSError:
        return "none"
if cmd == "up":
    open(state, "w").write("running")
    print("DOCKER-STDOUT-LEAK")                       # never reaches the runner's own stdio (S-5)
    sys.stderr.write("DOCKER-STDERR-LEAK\\n")
elif cmd in ("stop", "kill", "rm", "down"):
    open(state, "w").write("exited")
elif cmd == "ps":
    print(json.dumps([{"Name": "fake-chat-1", "Service": "chat", "State": get(), "Health": "healthy", "ExitCode": 0}]))
elif cmd == "config":
    if "--services" in sub:
        print("chat")
    else:
        print(json.dumps({"services": {"chat": {"environment": {"MARK": "CONFIG-ONLY-7f3a"},
                                                "ports": [{"published": "4242", "target": 8000, "host_ip": "0.0.0.0"}]}}}))
elif cmd == "logs":
    with open(state + ".followers", "a") as f:
        f.write("%%d\\n" %% os.getpid())
    for _ in range(300):
        print("fake log line", flush=True)
        time.sleep(0.2)
'''

FAKE_TEMPLATE = {
    "schema": 1, "name": "chat-fake",
    "components": {"backend": {
        "type": "service",
        "source": {"compose": {"file": "../../../compose/compose.yml", "services": ["chat"],
                               "env": {"CHAT_PORT": "${port:backend.api}"}}},
        "env": {"CHAT_SECRET": {"secret": "CHAT_SECRET"}},
        "surfaces": {"api": {"type": "http"}, "logs": {"type": "logs"}},
        "ready": {"compose": True, "timeout": "5s"},
        "invariants": {"settle": "20ms"}}}}


class ComposeFakeCase(RunCase):
    """The compose source against a fake `docker` that logs argv, env and the env file."""

    def setUp(self):
        RunCase.setUp(self)
        fake = self.p.bin / "docker"
        fake.write_text(FAKE_DOCKER % {"python": sys.executable})
        fake.chmod(0o755)
        self.log = self.p.root / "docker-log.jsonl"
        self.state = self.p.root / "docker-state"
        (self.p.testbeds / "chat-fake").mkdir()
        self.p.template_file("chat-fake").write_text(json.dumps(FAKE_TEMPLATE))
        (self.p.root / "compose" / ("." + "env")).write_text("CHAT_PORT=1\n")   # must not be read implicitly
        self.scenario("smoke.json", [{"component": "backend", "surface": "logs",
                                      "wait": {"regex": "fake log line", "timeout": "3s"}},
                                     {"kill": "backend", "grace": "1s"}, {"restart": "backend"}],
                      testbed="chat-fake")

    def env(self, **extra):
        return self.p.env(DOCKER_FAKE_LOG=str(self.log), DOCKER_FAKE_STATE=str(self.state), COMPOSE_FILE="/nope.yml",
                          COMPOSE_PROJECT_NAME="other", RUNNER_ONLY_MARK="1", **extra)

    def calls(self):
        return [json.loads(l) for l in self.log.read_text().splitlines()]


class TestComposeFake(ComposeFakeCase):
    def test_command_lines_env_file_and_warning(self):
        r, res = self.run_tb(name="chat-fake", env=self.env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        iid = res["instance"]
        inst_dir = str(self.p.instances_dir / iid)
        calls = self.calls()
        prefix = ["compose", "-p", iid, "-f", os.path.realpath(str(self.p.root / "compose" / "compose.yml")),
                  "--env-file", os.path.join(inst_dir, "compose.env")]
        for c in calls:
            self.assertEqual(c["argv"][:7], prefix)
            self.assertEqual(c["cwd"], os.path.realpath(inst_dir))
            for bad in ("COMPOSE_FILE", "COMPOSE_PROJECT_NAME", "RUNNER_ONLY_MARK", "CHAT_SECRET"):
                self.assertNotIn(bad, c["env"])
            self.assertIn("V1RUS_TESTBED_INSTANCE", c["env"])
        ups = [c for c in calls if c["argv"][7:] == ["up", "-d", "chat"]]
        self.assertEqual(len(ups), 2)                                 # start and the restart step
        port = manifest_of(res)["components"]["backend"]["ports"]["api"]
        self.assertIn("CHAT_PORT='%d'\n" % port, ups[0]["env_file"])
        self.assertEqual(calls[-1]["argv"][7:], ["down", "-v", "--remove-orphans"])
        self.assertTrue(any(c["argv"][7:9] == ["kill", "-s"] for c in calls))
        self.assertIn("publishes port 4242 on 0.0.0.0", r.stderr)
        self.assertTrue(any("4242" in n for n in manifest_of(res)["notes"]))
        self.assertNotIn("CONFIG-ONLY-7f3a", r.stdout + r.stderr)
        for f in (self.p.testbeds / "runs").rglob("*"):
            if f.is_file():
                self.assertNotIn("CONFIG-ONLY-7f3a", f.read_text(errors="replace"), str(f))
        for pid in (self.state.parent / (self.state.name + ".followers")).read_text().split():
            deadline = time.monotonic() + 3 * SLOW
            while tb.pid_alive(int(pid)) and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertFalse(tb.pid_alive(int(pid)), "log follower %s left running" % pid)
        self.assertEqual(self.p.instances(), [])

    def test_docker_missing(self):
        r = self.p.cli("up", "chat-fake", env=self.env(PATH=str(self.p.bin.parent / "empty")))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("stage start", r.stderr)
        self.assertIn("docker with the compose plugin was not found", r.stderr)
        self.assertEqual(self.p.instances(), [])


@unittest.skipUnless(os.environ.get("V1RUS_TESTBED_DOCKER_TESTS") == "1",
                     "Docker tests are opt-in: set V1RUS_TESTBED_DOCKER_TESTS=1")
class TestComposeDocker(RunCase):
    def projects(self):
        out = subprocess.run(["docker", "compose", "ls", "-a", "--format", "json"], capture_output=True, text=True,
                             timeout=60).stdout
        return {p.get("Name") for p in (json.loads(out) if out.strip() else [])}

    def test_compose_demo_run(self):
        r, res = self.run_tb(name="chat-compose", timeout=900)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([s["verdict"] for s in res["scenarios"]], ["pass", "pass", "pass"])
        self.assertEqual([x["before"] for x in manifest_of(res)["resets"]], ["kill-restart", "wiped"])
        self.assertNotIn(res["instance"], self.projects())

    def test_loopback_only_and_two_instances(self):
        ids = []
        for _ in range(2):
            r = self.p.cli("up", "chat-compose", timeout=900)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            ids.append(r.stdout.strip())
        ports = [self.p.instance(i)["ports"]["backend.api"] for i in ids]
        self.assertNotEqual(ports[0], ports[1])
        for iid in ids:
            container = self.p.instance(iid)["components"]["backend"]["containers"][0]
            out = subprocess.run(["docker", "port", container, "8000"], capture_output=True, text=True,
                                 timeout=60).stdout.split()
            self.assertTrue(out and all(o.startswith("127.0.0.1:") for o in out), out)
        self.assertIn("  running", self.p.cli("status", ids[0]).stdout)            # C5: asked from docker
        r = self.p.cli("down", "--all", timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(set(ids) & self.projects())


class TestCompat(unittest.TestCase):
    def test_python39_syntax_and_stdlib(self):
        import ast
        for f in (RUNNER, DEMO / "service" / "chat.py", Path(__file__)):
            with self.subTest(file=f.name):
                ast.parse(f.read_text(encoding="utf-8"), feature_version=(3, 9))
        src = RUNNER.read_text(encoding="utf-8")
        self.assertTrue(src.startswith("#!/usr/bin/env python3\n"))
        self.assertTrue(os.access(str(RUNNER), os.X_OK))
        self.assertIn("Templates and scenarios are code", src)

    def test_secret_patterns_cover_the_guard(self):
        guard = ROOT / "plugins" / "v1rus-core" / "hooks" / "secrets-guard.py"
        loader = importlib.machinery.SourceFileLoader("secrets_guard_t", str(guard))
        spec = importlib.util.spec_from_loader("secrets_guard_t", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        for p in mod.BLOCKED_PATHS:
            self.assertIn(p, tb.SECRET_PATH_PATTERNS)



# =========================================================================== test-plan coverage additions
#
# TC ids follow the sections of .claude/tasks/testbed-core-runner/test-plan.md:
# VAL validation, SUB substitution, RED redaction, VER verdicts, UNI units, PRC processes, PRV private
# files, PRT ports, LIF lifecycle, SRF surfaces, TML timeline, CND conditions, RST reset/retry,
# INV invariants, EVD evidence, CLI run CLI, INT interruption, CMP compose, HRN harness, CPT compat.
# Classes above map as: TestValidate VAL-01/04/05, TestSubstitution SUB-*, TestRedaction RED-01/03/05/07/08,
# TestLifecycle LIF-*, TestProcesses PRC-01/02/05/06/07/08, TestPorts PRT-01/02, TestVerdicts VER-01,
# TestRunCli CLI-*/CND-*/TML-*, TestSurfaces SRF-*, TestConditions CND-01/06 TML-03, TestResetRetry RST-*,
# TestInvariants INV-*, TestInterrupt INT-01/02/03, TestRetention/TestRunRetention EVD-04/05/06,
# TestComposeFake CMP-01..05, TestComposeDocker CMP-06, TestCompat CPT-01 UNI-03.


def run_in_process(project, argv, **env):
    """tb.main(argv) in this process with the demo env; -> (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    base = {"PATH": project.env()["PATH"], "CHAT_SECRET": SECRET}
    base.update(env)
    with mock.patch.dict(os.environ, base), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = tb.main(list(argv) + ["--project", str(project.root)])
    return rc, out.getvalue(), err.getvalue()


def secret_forms(value):
    return sorted(f for f in tb.Redactor.encodings(value) if len(f) >= tb.Redactor.MIN_LEN)


class TestValidateEdges(TestbedCase):
    """VAL-02, VAL-03, VAL-04 (rest of the edge list), VAL-05 (cli argv), VAL-06, VAL-07; in process."""

    def validate(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = tb.main(["validate", "chat", "--project", str(self.p.root)])
        return rc, out.getvalue()

    def assertInvalid(self, want, lines=None):
        rc, out = self.validate()
        self.assertEqual(rc, 4, out)
        self.assertIn(want, out)
        if lines is not None:
            self.assertEqual(len(out.splitlines()), lines, out)
        return out

    def test_template_edges(self):  # VAL-04 (template part)
        original = self.p.template_file("chat").read_text(encoding="utf-8")

        def comp(d):
            return d["components"]["backend"]

        ext = {"type": "service", "source": {"external": {"urls": {"api": "http://${env:H}/x"}}},
               "surfaces": {"api": {"type": "http"}}}
        (self.p.root / "service" / "other.yml").write_text("services: {}\n")
        cases = [
            ("unknown surface type", lambda d: comp(d)["surfaces"].update(q={"type": "grpc"}),
             "components.backend.surfaces.q.type: unknown surface type 'grpc'"),
            ("unknown key", lambda d: comp(d).update(colour="red"), "components.backend.colour: unknown key"),
            ("missing link target", lambda d: comp(d).update(links=["nope"]),
             "components.backend.links.0: unknown component 'nope'"),
            ("role on a missing component", lambda d: d["roles"]["alice"].update(component="nope"),
             "roles.alice.component: unknown component 'nope'"),
            ("external url not a whole placeholder", lambda d: d["components"].update(ext=ext),
             "components.ext.source.external.urls.api: external URLs come only as one ${env:NAME}"),
            ("files root /etc", lambda d: comp(d)["surfaces"]["fs"].update(root="/etc"),
             "components.backend.surfaces.fs.root: root must be relative to the project"),
            ("sql path outside", lambda d: comp(d)["surfaces"]["db"].update(path="/tmp/x.db"),
             "components.backend.surfaces.db.path: path must be relative to the project"),
            ("sql path leaves the instance", lambda d: comp(d)["surfaces"]["db"].update(
                path="${dir:backend}/../../../../x.db"), "components.backend.surfaces.db.path: path leaves the instance"),
            ("name drivers", lambda d: d.update(name="drivers"), "name: 'drivers' is reserved"),
            ("name .hidden", lambda d: d.update(name=".hidden"), "name: '.hidden' is reserved"),
            ("two compose files", lambda d: d["components"].update(
                c1={"type": "service", "source": {"compose": {"file": "../../../compose/compose.yml", "services": ["a"]}}},
                c2={"type": "service", "source": {"compose": {"file": "../../../service/other.yml", "services": ["b"]}}}),
             "components: one compose file per instance in this runner version"),
            ("capture in a component seed", lambda d: comp(d).update(seed=[{"surface": "api", "request": {"method": "GET", "path": "/health"},
                                                                  "capture": {"x": "status"}}]),
             "components.backend.seed.0.capture: capture is not allowed in a seed"),
        ]
        for label, fn, want in cases:
            with self.subTest(case=label):
                self.p.edit_template("chat", fn)
                try:
                    self.assertInvalid(".claude/testbeds/chat/testbed.json: " + want)
                finally:
                    self.p.template_file("chat").write_text(original, encoding="utf-8")

    def test_unknown_source_key_is_a_note_only(self):  # VAL-04 unknown source key
        self.p.edit_template("chat", lambda d: d["components"]["backend"].update(source={"build": {"x": 1}}))
        rc, out = self.validate()
        self.assertEqual(rc, 0, out)
        self.assertIn("source 'build' is not supported by this runner version", out)
        self.assertTrue(out.startswith("OK\n"))

    def test_scenario_edges(self):  # VAL-02 (bad GUI key), VAL-03 (flat query), VAL-04 (scenario part)
        api = dict(HEALTH)
        fs = {"component": "backend", "surface": "fs", "read": True}
        cases = [
            ("id a/b", {"id": "a/b"}, [api], "id: required, must match"),
            ("id -x", {"id": "-x"}, [api], "id: required, must match"),
            ("step name with a space", {}, [dict(api, name="has space")], "steps.0.name: must match"),
            ("include ../../outside.json", {}, [{"include": "../../outside.json", "as": "alice"}],
             "steps.0.include: include must name a file inside scenarios/common/"),
            ("unknown actor", {}, [{"actor": "carol", "surface": "api", "request": {"method": "GET", "path": "/"}}],
             "steps.0.actor: unknown role 'carol'"),
            ("as not a role", {}, [{"include": "common/login.json", "as": "carol"}], "steps.0.as: 'carol' is not a role"),
            ("${ in exec.sql", {}, [{"component": "backend", "surface": "db", "exec": {"sql": "delete from t where x = ${x}"}}],
             "steps.0.exec.sql: SQL text must not contain ${...}"),
            ("old flat query", {}, [{"component": "backend", "surface": "db", "query": "select 1", "expect": {"equals": 1}}],
             "steps.0.query: not valid for a sql step"),
            ("absolute file path", {}, [dict(fs, path="/etc/passwd")], "steps.0.path: must be relative to the surface root"),
            ("path .env", {}, [dict(fs, path="." + "env")], "steps.0.path: matches a protected path pattern"),
            ("path .git/config", {}, [dict(fs, path=".git/config")], "steps.0.path: matches a protected path pattern"),
            ("path id_rsa", {}, [dict(fs, path="id_rsa")], "steps.0.path: matches a protected path pattern"),
            ("path secrets/x", {}, [dict(fs, path="secrets/x")], "steps.0.path: matches a protected path pattern"),
            ("path under .instances", {}, [dict(fs, path=".claude/testbeds/.instances/x/data/a")],
             "steps.0.path: matches a protected path pattern"),
            ("lane reads a sibling's capture", {}, [{"parallel": {
                "alice": [{"surface": "api", "request": {"method": "GET", "path": "/health"}, "capture": {"a": "status"}}],
                "bob": [{"surface": "api", "request": {"method": "GET", "path": "/${a}"}}]}}],
             "${a} is captured in parallel lane 'alice'; other lanes see it only after the join"),
            ("vars default references another", {"vars": {"a": "1", "b": "${a}"}}, [api],
             "vars.b: a vars default may not reference another variable"),
            ("unterminated ${", {}, [dict(api, request={"method": "GET", "path": "/${x"})], "unterminated ${"),
            ("GUI step with an unknown key", {}, [{"actor": "alice", "surface": "web", "do": "tap",
                                                  "target": {"id": "send"}, "colour": "red"}],
             "steps.0.colour: not valid for a web-gui step"),
            ("unknown step key", {}, [dict(api, colour="red")], "steps.0.colour: not valid for a http step"),
        ]
        for label, extra, steps, want in cases:
            with self.subTest(case=label):
                obj = {"schema": 1, "id": "bad", "testbed": "chat", "vars": {"x": "1"}, "steps": steps}
                obj.update(extra)
                f = self.p.write_scenario("chat", "x/bad.json", obj)
                try:
                    out = self.assertInvalid(want)
                    self.assertIn(".claude/testbeds/chat/scenarios/x/bad.json: ", out)
                finally:
                    f.unlink()

    def test_valid_design_forms(self):  # VAL-02 (GUI §9 shape), VAL-03 (SQL design form)
        self.p.write_scenario("chat", "x/good.json", {"schema": 1, "id": "good", "testbed": "chat", "steps": [
            {"actor": "alice", "surface": "web", "do": "type", "target": {"id": "msg"}, "text": "hi"},
            {"actor": "alice", "surface": "web", "wait": {"visible": {"text": "hi"}}},
            {"component": "backend", "surface": "db", "exec": {"sql": "insert into t values (:a)", "params": {"a": "1"}}},
            {"component": "backend", "surface": "db", "expect": {"query": "select count(*) from t where a = ?",
                                                                  "params": ["1"], "count": 1}},
            {"component": "backend", "surface": "db", "expect": {"query": "select a from t", "rows": [{"a": "1"}]}},
            {"component": "backend", "surface": "db", "expect": {"query": "select 1", "equals": 1}}]})
        rc, out = self.validate()
        self.assertEqual((rc, out), (0, "OK\n"))

    def test_env_in_cli_argv_is_a_warning(self):  # VAL-05 (cli run argv)
        self.p.write_scenario("chat", "x/w.json", {"schema": 1, "id": "w", "testbed": "chat", "steps": [
            {"component": "backend", "surface": "sh", "run": ["echo", "${env:TOKEN}"]}]})
        rc, out = self.validate()
        self.assertEqual(rc, 0, out)
        self.assertIn("warning: .claude/testbeds/chat/scenarios/x/w.json: steps.0.run: ${env:TOKEN} in argv is visible in ps",
                      out)

    def test_symlinked_include_cycle_and_duplicate_ids(self):  # VAL-04 include symlink/cycle, duplicate ids
        common = self.p.testbeds / "chat" / "scenarios" / "common"
        (self.p.root / "outside.json").write_text(json.dumps({"schema": 1, "id": "o", "steps": []}))
        os.symlink(str(self.p.root / "outside.json"), str(common / "link.json"))
        self.p.write_scenario("chat", "x/a.json", {"schema": 1, "id": "a", "testbed": "chat",
                                                   "steps": [{"include": "common/link.json", "as": "alice"}]})
        self.assertInvalid("scenarios/x/a.json: steps.0.include: include must name a file inside scenarios/common/")
        (common / "link.json").unlink()
        self.p.write_scenario("chat", "common/c1.json", {"schema": 1, "id": "c1",
                                                         "steps": [{"include": "common/c2.json", "as": "alice"}]})
        self.p.write_scenario("chat", "common/c2.json", {"schema": 1, "id": "c2",
                                                         "steps": [{"include": "common/c1.json", "as": "alice"}]})
        self.p.write_scenario("chat", "x/a.json", {"schema": 1, "id": "a", "testbed": "chat",
                                                   "steps": [{"include": "common/c1.json", "as": "alice"}]})
        self.p.write_scenario("chat", "x/dup.json", {"schema": 1, "id": "two-actors", "testbed": "chat", "steps": [HEALTH]})
        out = self.assertInvalid("include cycle: common/c1.json -> common/c2.json -> common/c1.json")
        self.assertIn("scenarios/x/dup.json: id: duplicate scenario id 'two-actors'", out)

    def test_several_problems_one_line_each(self):  # VAL-06
        self.p.write_scenario("chat", "x/many.json", {"schema": 1, "id": "many", "testbed": "chat", "steps": [
            dict(HEALTH, colour=1), {"component": "backend", "surface": "nope"}, {"include": "common/login.json", "as": "carol"}]})
        out = self.assertInvalid("steps.0.colour", lines=3)
        self.assertIn("steps.1.surface", out)
        self.assertIn("steps.2.as", out)
        for line in out.splitlines():
            self.assertTrue(line.startswith(".claude/testbeds/chat/scenarios/x/many.json: steps."), line)

    def test_fragments_are_validated_but_never_run(self):  # VAL-07
        f = self.p.write_scenario("chat", "common/f.json", {"schema": 1, "id": "f", "colour": 1, "steps": []})
        self.assertInvalid("scenarios/common/f.json: colour: unknown key")
        f.unlink()
        self.p.write_scenario("chat", "common/g.json", {"schema": 1, "id": "g", "steps": [{"surface": "api", "request": {"method": "GET", "path": "/health"}, "colour": 1}]})
        self.p.write_scenario("chat", "x/inc.json", {"schema": 1, "id": "inc", "testbed": "chat",
                                                     "steps": [{"include": "common/g.json", "as": "alice"}]})
        self.assertInvalid("colour: not valid for a http step")
        (self.p.testbeds / "chat" / "scenarios" / "common" / "g.json").unlink()
        (self.p.testbeds / "chat" / "scenarios" / "x" / "inc.json").unlink()
        rc, out, err = run_in_process(self.p, ["run", "chat", "--scenario", "login"])
        self.assertEqual(rc, 4, out + err)
        self.assertIn("unknown scenario: login", err)


class TestUnits(unittest.TestCase):
    """UNI-01, UNI-02, SUB step scope, RED longest-first / headers / body cap / tail offsets, SRF swap check."""

    def test_parse_duration(self):  # UNI-01
        for raw, want in (("500ms", 0.5), ("10s", 10.0), ("2m", 120.0), ("1h", 3600.0), (3, 3.0), ("1.5", 1.5), (0, 0.0)):
            self.assertEqual(tb.parse_duration(raw), want, raw)
        self.assertEqual(tb.parse_duration(None, 7.0), 7.0)
        for bad in ("abc", -1, True, "5 s", "1d"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                tb.parse_duration(bad)

    def test_id_formats_and_order(self):  # UNI-01 (AC-2, AC-11)
        self.assertRegex(tb.new_run_id(), r"^\d{8}-\d{6}-[0-9a-f]{6}$")
        self.assertRegex(tb.new_instance_id("chat"), r"^chat-[0-9a-f]{8}$")
        self.assertNotEqual(tb.new_instance_id("chat"), tb.new_instance_id("chat"))
        comps = {"d": {"links": ["b"]}, "c": {"links": ["a"]}, "b": {}, "a": {}}
        self.assertEqual(tb.topo_order(comps), ["a", "b", "c", "d"])
        self.assertEqual(tb.topo_order({"z": {}, "y": {"links": ["z"]}}), ["z", "y"])
        with self.assertRaises(ValueError):
            tb.topo_order({"a": {"links": ["b"]}, "b": {"links": ["a"]}})

    def test_safe_name(self):  # UNI-02 (S-4)
        self.assertEqual(tb.safe_name("step.2/login.1"), "step.2__login.1")
        self.assertEqual(tb.safe_name("step.1/outer.1/login.1"), "step.1__outer.1__login.1")

    def test_step_scope_accepts_template_namespaces(self):  # SUB (step scope accepts template namespaces)
        class FakeTb:
            def value(self, ns, arg):
                return "%s:%s" % (ns, arg)

        s = tb.Scope(tb.STEP_NS, tb=FakeTb(), vars={}, run={"id": "R", "attempt": 1, "uid": "u"},
                     redactor=tb.Redactor())
        self.assertEqual(tb.subst("${port:backend.api}", s), "port:backend.api")
        self.assertEqual(tb.subst("${dir:backend}", s), "dir:backend")

    def test_longest_form_first(self):  # RED-02
        r = tb.Redactor()
        r.add("abcdef", "SHORT")
        r.add("abcdefXYZ", "LONG")
        self.assertEqual(r.redact("<abcdefXYZ> <abcdef>"), "<[REDACTED:LONG]> <[REDACTED:SHORT]>")

    def test_all_sensitive_headers_masked(self):  # RED-06
        hs = [("authorization", "Bearer t"), ("Cookie", "a=b"), ("Set-Cookie", "s=1"),
              ("Proxy-Authorization", "Basic x"), ("X-Other", "keep")]
        self.assertEqual(tb.mask_headers(hs), [("authorization", "[MASKED]"), ("Cookie", "[MASKED]"),
                                               ("Set-Cookie", "[MASKED]"), ("Proxy-Authorization", "[MASKED]"),
                                               ("X-Other", "keep")])
        self.assertEqual(tb.mask_headers({"COOKIE": "a"}), {"COOKIE": "[MASKED]"})

    def assertNoPartial(self, out):
        for i in range(len(SECRET) - 3):
            self.assertNotIn(SECRET[i:i + 4], out, "partial secret %r left" % SECRET[i:i + 4])

    def test_tail_cut_inside_the_secret(self):  # RED-03 (64 KB tail, cut at every offset in the secret)
        r = tb.Redactor()
        r.add(SECRET, "S")
        n = 64 * 1024
        for k in range(1, len(SECRET)):
            with self.subTest(k=k):
                data = b"x" * 5000 + SECRET.encode() + b"f" * (n - k)
                self.assertNoPartial(r.tail(data, n))

    def test_body_cap_cut_inside_the_secret(self):  # RED-03 (body cut at the 64 KB cap)
        r = tb.Redactor()
        r.add(SECRET, "S")
        ev = tb.Evidence(tempfile.gettempdir(), r)
        for k in (1, 3, len(SECRET) // 2, len(SECRET) - 1):
            with self.subTest(k=k):
                data = b"x" * (ev.cap - k) + SECRET.encode() + b"f" * 100
                out = ev.body(data)
                self.assertNoPartial(out)
                self.assertIn("[truncated: %d bytes in total]" % len(data), out)

    def test_open_checked_detects_a_swap_and_a_final_symlink(self):  # SRF files swap check (S-10)
        d = tempfile.mkdtemp()
        try:
            a, b = os.path.join(d, "a"), os.path.join(d, "b")
            for f in (a, b):
                Path(f).write_text(f)
            with self.assertRaises(tb.PathRejected) as cm:      # realpath said "b", the fd is "a"
                tb.open_checked(a, b, os.O_RDONLY, tb.file_identity(b))
            self.assertIn("changed while it was opened", str(cm.exception))
            os.close(tb.open_checked(a, a, os.O_RDONLY, tb.file_identity(a)))
            # S8: the identity is the one taken at check time, not a fresh stat of the path: a file
            # replaced at the same path after the check is rejected
            ident = tb.file_identity(a)
            os.unlink(a)
            Path(a).write_text("replaced")
            with self.assertRaises(tb.PathRejected):
                tb.open_checked(a, a, os.O_RDONLY, ident)
            # a create (nothing there at check time) must still resolve to the approved realpath
            c = os.path.join(d, "c")
            os.close(tb.open_checked(c, c, os.O_WRONLY | os.O_CREAT, None))
            with self.assertRaises(tb.PathRejected):
                tb.open_checked(os.path.join(d, "e"), os.path.join(d, "elsewhere"), os.O_WRONLY | os.O_CREAT, None)
            link = os.path.join(d, "link")
            os.symlink(a, link)
            with self.assertRaises(tb.PathRejected) as cm:
                tb.open_checked(link, a, os.O_RDONLY, tb.file_identity(a))
            self.assertIn("is a symbolic link", str(cm.exception))
        finally:
            shutil.rmtree(d)

    def test_proc_start_differs_between_processes(self):  # PRC-01
        kids = [subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"]) for _ in range(2)]
        try:
            pairs = {(k.pid, tb.proc_start(k.pid)) for k in kids}
            self.assertEqual(len(pairs), 2)
            self.assertNotIn((os.getpid(), tb.proc_start(os.getpid())), pairs)
        finally:
            for k in kids:
                k.kill()
                k.wait()


def fake_instance(project, iid, components=None, **data):
    """An instance dir with only an instance.json (no processes started by the runner)."""
    d = project.instances_dir / iid
    d.mkdir(parents=True)
    rec = {"schema": 1, "id": iid, "testbed": "chat", "kept": True, "owner": None, "state": "up",
           "order": sorted(components or {}), "components": components or {}, "ports": {}}
    rec.update(data)
    (d / "instance.json").write_text(json.dumps(rec))
    return d


class TestProcessesMore(TestbedCase):
    """PRC-02 pid reuse via `down`, PRC-03/04 marker, PRC-05 markers on every child, PRC-06 lock on
    run --instance and the reaper, PRC-07 orphans at up / live owner, PRC-08 newer schema."""

    def sleeper(self, script, marker=None):
        env = dict(os.environ)
        env.pop(tb.MARKER_ENV, None)
        if marker:
            env[tb.MARKER_ENV] = marker
        return subprocess.Popen(["/bin/sh", "-c", script], env=env, start_new_session=True,
                                stdout=subprocess.PIPE, text=True)

    def test_down_never_signals_a_reused_pid(self):  # PRC-02
        p = self.sleeper("exec sleep 30")
        try:
            iid = "chat-0000aaaa"
            fake_instance(self.p, iid, {"backend": {"source": "process", "pgid": p.pid, "start": "not-the-start"}})
            r = self.p.cli("down", iid)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.p.instances(), [])
            time.sleep(0.2)
            self.assertIsNone(p.poll(), "a process whose start time does not match must not be signalled")
        finally:
            p.kill()
            p.wait()
            p.stdout.close()

    def leader_gone(self, marker):
        """A leader that started a grandchild in its group and exited (reaped). -> grandchild pid."""
        p = self.sleeper("sleep 30 & echo $!", marker=marker)
        gc = int(p.stdout.readline())
        p.wait()
        p.stdout.close()
        return p.pid, gc

    def test_leader_gone_with_marker_is_killed(self):  # PRC-03 (S-7, A5 b)
        iid = "chat-0000bbbb"
        pgid, gc = self.leader_gone(iid)
        try:
            self.assertFalse(tb.pid_alive(pgid))
            self.assertTrue(tb.pid_alive(gc))
            fake_instance(self.p, iid, {"backend": {"source": "process", "pgid": pgid, "start": 1}})
            r = self.p.cli("down", iid)
            self.assertEqual(r.returncode, 0, r.stderr)
            deadline = time.monotonic() + 5 * SLOW
            while tb.pid_alive(gc) and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertFalse(tb.pid_alive(gc), "the marked grandchild must be killed")
        finally:
            with contextlib.suppress(OSError):
                os.kill(gc, signal.SIGKILL)

    def test_leader_gone_without_marker_is_left_alone(self):  # PRC-04 (S-7)
        for label, marker in (("no marker", None), ("another instance", "chat-ffffffff")):
            with self.subTest(case=label):
                iid = "chat-0000cc%02d" % len(label)
                pgid, gc = self.leader_gone(marker)
                start = tb.proc_start(gc)
                try:
                    fake_instance(self.p, iid, {"backend": {"source": "process", "pgid": pgid, "start": 1}})
                    r = self.p.cli("down", iid)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    time.sleep(0.2)
                    self.assertEqual(tb.proc_start(gc), start, "an unmarked group must never be signalled")
                finally:
                    with contextlib.suppress(OSError):
                        os.kill(gc, signal.SIGKILL)

    def test_lock_refuses_run_and_the_reaper(self):  # PRC-06 (AC-4)
        iid = self.p.cli("up", "chat").stdout.strip()
        path = self.p.instances_dir / iid / "instance.json"
        data = json.loads(path.read_text())
        data.update(kept=False, owner={"pid": 999999999, "start": 1})     # an orphan, but locked
        path.write_text(json.dumps(data))
        lock = tb.Instance(tb.Locations(str(self.p.root)), iid).lock()
        self.assertTrue(lock.acquire(command="test holder"))
        try:
            r = self.p.cli("down", "--orphans")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.p.instances(), [iid], "the reaper must skip a locked instance")
            r = self.p.cli("run", "chat", "--instance", iid, "--scenario", "two-actors")
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("is locked by pid %d (test holder)" % os.getpid(), r.stderr)
        finally:
            lock.release()
        rec = data["components"]["backend"]
        self.assertIn("removed orphan %s" % iid, self.p.cli("down", "--orphans").stdout)
        self.assertGroupDead(rec["pgid"], rec["start"])

    def test_orphans_reaped_at_up_live_owner_survives(self):  # PRC-07 (AC-4)
        dead = "chat-0000dddd"
        live = "chat-0000eeee"
        fake_instance(self.p, dead, kept=False, owner={"pid": 999999999, "start": 1})
        fake_instance(self.p, live, kept=False, owner={"pid": os.getpid(), "start": tb.proc_start(os.getpid())})
        r = self.p.cli("up", "chat")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(self.p.instances()), sorted([live, r.stdout.strip()]))
        self.p.cli("down", r.stdout.strip())
        self.p.cli("down", "--orphans")
        self.assertIn(live, self.p.instances(), "an instance whose owner is alive is not an orphan")

    def test_newer_schema_is_left_to_the_newer_runner(self):  # PRC-08 (A-5)
        iid = "chat-0000ffff"
        fake_instance(self.p, iid, schema=2, kept=False, owner={"pid": 999999999, "start": 1})
        r = self.p.cli("down", "--orphans")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.p.instances(), [iid], "the reaper must leave a newer instance alone")
        r = self.p.cli("run", "chat", "--instance", iid, "--scenario", "two-actors")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("created by a newer runner", r.stderr)
        shutil.rmtree(str(self.p.instances_dir / iid))

    def test_ready_cmd_child_carries_the_marker_and_no_stdio_leaks(self):  # PRC-05, RED-10 (process, ready cmd)
        self.p.edit_template("chat", lambda d: d["components"]["backend"]["ready"].update(cmd=[
            "sh", "-c", "echo READY-STDOUT-LEAK; echo READY-STDERR-LEAK >&2; "
                        'echo $V1RUS_TESTBED_INSTANCE > "$1"/ready-marker', "sh", "${dir:backend}"]))
        r = self.p.cli("up", "chat")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        iid = r.stdout.strip()
        marker = (self.p.instances_dir / iid / "data" / "backend" / "ready-marker").read_text().strip()
        self.assertEqual(marker, iid)
        for leak in ("READY-STDOUT-LEAK", "READY-STDERR-LEAK", "chat listening"):
            self.assertNotIn(leak, r.stdout + r.stderr)
        self.assertIn("chat listening", (self.p.instances_dir / iid / "logs" / "backend.log").read_text())


class TestPrivateAndPorts(TestbedCase):
    """PRV-01 modes under umask 022 (compose.env too), PRV-02 instance.json content, PRV-03 no tmp files,
    PRT-03 ports recorded before start, RED-10 (docker child stdio), LIF log location."""

    def test_modes_content_and_no_tmp_files(self):  # PRV-01, PRV-02, PRV-03, CMP stdio (S-5)
        fake = self.p.bin / "docker"
        fake.write_text(FAKE_DOCKER % {"python": sys.executable})
        fake.chmod(0o755)
        (self.p.testbeds / "chat-fake").mkdir()
        self.p.template_file("chat-fake").write_text(json.dumps(FAKE_TEMPLATE))
        env = self.p.env(DOCKER_FAKE_LOG=str(self.p.root / "docker-log.jsonl"),
                         DOCKER_FAKE_STATE=str(self.p.root / "docker-state"))
        old = os.umask(0o022)
        try:
            r = self.p.cli("up", "chat-fake", "--var", "token=raw-var-value-123", "--label", "priv", env=env)
            r2 = self.p.cli("up", "chat", "--var", "token=raw-var-value-123")
        finally:
            os.umask(old)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        for leak in ("DOCKER-STDOUT-LEAK", "DOCKER-STDERR-LEAK"):
            self.assertNotIn(leak, r.stdout + r.stderr)
        for iid, files in ((r.stdout.strip(), ("instance.json", "secrets.json", "compose.env")),
                           (r2.stdout.strip(), ("instance.json", "secrets.json"))):
            d = self.p.instances_dir / iid
            self.assertEqual(os.stat(str(d)).st_mode & 0o777, 0o700)
            for f in files:
                self.assertEqual(os.stat(str(d / f)).st_mode & 0o777, 0o600, f)
            for sub in ("data", "logs"):
                self.assertEqual(os.stat(str(d / sub)).st_mode & 0o777, 0o700, sub)
            self.assertEqual([n for n in os.listdir(str(d)) if n.startswith((".tmp", "tmp"))], [])
            data = self.p.instance(iid)
            self.assertEqual(data["vars"], {"token": "raw-var-value-123"})
            self.assertEqual(data["runner_version"], tb.RUNNER_VERSION)
            self.assertEqual(data["components"]["backend"]["surfaces"]["api"], {"driver": "builtin", "handles": None})
        self.assertIn("CHAT_SECRET=", (self.p.instances_dir / r.stdout.strip() / "compose.env").read_text())
        d2 = self.p.instances_dir / r2.stdout.strip()
        self.assertTrue((d2 / "logs" / "backend.log").is_file())
        self.assertFalse(list((d2 / "data").rglob("*.log")), "the log lives outside the data directory")
        self.assertEqual((self.p.instances_dir / ".gitignore").read_text(), "*\n")
        self.assertEqual(self.p.cli("down", "--all", env=env).returncode, 0)

    def test_ports_recorded_before_start(self):  # PRT-03
        seen = []
        real = tb.ProcessSource.start

        def spy(src):
            seen.append(json.loads(Path(src.tb.inst.file).read_text())["ports"])
            return real(src)

        with mock.patch.object(tb.ProcessSource, "start", spy):
            rc, out, err = run_in_process(self.p, ["up", "chat"])
        self.assertEqual(rc, 0, err)
        self.assertEqual(seen, [self.p.instance(out.strip())["ports"]])
        self.assertIn("backend.api", seen[0])


class TestLifecycleMore(TestbedCase):
    """LIF fast fail on process exit, build source stage start, component seed failures (5xx and fail-mode
    log hit, stage seed)."""

    def test_start_failures_name_component_and_stage(self):
        cases = [
            ("process exits", lambda d: d["components"]["backend"].update(
                source={"process": {"cmd": ["python3", "-c", "import sys; sys.exit(3)"]}},
                ready={"http": "/health", "timeout": "5s"}), "component backend, stage ready", "exited with code 3"),
            ("build source", lambda d: d["components"]["backend"].update(source={"build": {"x": 1}}),
             "component backend, stage start", "source 'build' is not supported by this runner version"),
            ("component seed 5xx", lambda d: d["components"]["backend"].update(
                source={"process": {"cmd": ["python3", "chat.py", "--port", "${port:backend.api}", "--db",
                                            "${dir:backend}/chat.db"], "cwd": "../../../service"}},
                ready={"http": "/health", "timeout": "5s"},
                seed=[{"surface": "api", "request": {"method": "GET", "path": "/boom"}}]),
             "component backend, stage seed", "invariant: 5xx"),
            ("component seed fail-mode log hit", lambda d: d["components"]["backend"].update(
                invariants={"settle": "20ms", "log_errors_fail": True},
                seed=[{"surface": "api", "request": {"method": "GET", "path": "/warn"}, "expect": {"status": 200}}]),
             "component backend, stage seed", "invariant: log error pattern of backend matched: FATAL"),
        ]
        for label, fn, stage, msg in cases:
            with self.subTest(case=label):
                self.p.edit_template("chat-never-ready", fn)
                t0 = time.monotonic()
                r = self.p.cli("up", "chat-never-ready")
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertLess(time.monotonic() - t0, 3 * SLOW + 1)
                self.assertIn(stage, r.stderr)
                self.assertIn(msg, r.stderr)
                self.assertEqual(r.stdout, "")
                self.assertEqual(self.p.instances(), [])


PAYLOADS = ("$(id)", "`id`", "'; touch pwned; '", '" ; touch pwned ; "', "a'b\"c", "$HOME")


class TestRunMore(RunCase):
    """TML-02 nested include, TML-05 checkpoint, TML setup failure, LIF URLs on 127.0.0.1, CLI --var
    override and --tags, RST runs counter at run start, PRC-05 cli marker, EVD-01/02/03, SRF http errors,
    SRF sql runtime containment and locked DB, CND kill-restart identity, INV kill/restart window,
    RST dependents restarted."""

    def test_misc_pass_run(self):
        self.p.write_scenario("chat", "common/outer.json", {"schema": 1, "id": "outer",
                                                            "steps": [{"include": "common/login.json", "as": "alice"}]})
        sh = {"component": "backend", "surface": "sh"}
        self.scenario("x/misc.json", [
            dict(sh, run="echo ${url:backend.api}", expect={"stdout_regex": "^http://127\\.0\\.0\\.1:[0-9]+\\n$"}),
            dict(sh, run=["echo", "${v}"], expect={"stdout_contains": "overridden"}),
            dict(sh, run=["python3", "-c", "import json, sys; print(json.load(open(sys.argv[1]))['runs'])",
                          "${dir:backend}/../../instance.json"], expect={"stdout_regex": "^1$"}),
            dict(sh, run=["sh", "-c", "echo $V1RUS_TESTBED_INSTANCE"], expect={"stdout_contains": "${instance.id}"}),
            {"checkpoint": "mid"},
            {"include": "common/outer.json", "as": "bob"},
            {"component": "backend", "surface": "api", "request": {"method": "GET", "path": "/me",
             "headers": {"Authorization": "Bearer ${role.alice.token}"}},
             "expect": {"status": 200, "json": [{"path": "name", "equals": "alice"}]}},
        ] + [dict(sh, shell=True, run="printf '%%s\\n' ${p%d} > payload-%d.txt" % (i, i)) for i in range(len(PAYLOADS))],
            vars=dict({"v": "default"}, **{"p%d" % i: "x" for i in range(len(PAYLOADS))}))
        payload_args = [a for i, p in enumerate(PAYLOADS) for a in ("--var", "p%d=%s" % (i, p))]
        r, res = self.run_tb("--scenario", "misc", "--var", "v=overridden", *payload_args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for i, p in enumerate(PAYLOADS):               # SUB shell payloads end to end (S-1)
            self.assertEqual((self.p.root / "scratch" / ("payload-%d.txt" % i)).read_text(), p + "\n")
        self.assertFalse((self.p.root / "scratch" / "pwned").exists())
        run = Path(res["paths"]["run"])
        self.assertRegex(run.name, r"^\d{8}-\d{6}-[0-9a-f]{6}$")                      # EVD-01
        lines = [json.loads(l) for l in (run / "misc" / "attempt-1" / "steps.jsonl").read_text().splitlines()]
        by = {l["name"]: l for l in lines}
        self.assertEqual(by["step.2"]["action"]["run"], ["echo", "overridden"])        # --var wins, never re-expanded
        self.assertEqual((by["step.5"]["kind"], by["step.5"]["verdict"], by["step.5"]["reason"]),
                         ("checkpoint", "pass", "checkpoint mid"))
        self.assertEqual(by["step.6/outer.1/login.1"]["verdict"], "pass")               # nested include
        m = manifest_of(res)
        for k in ("surfaces", "validate_warnings", "secret_warnings", "runner_version", "template_hash", "vars"):
            self.assertIn(k, m)
        self.assertEqual(m["vars"]["v"], "overridden")
        self.assertEqual(m["surfaces"]["backend.api"], {"driver": "builtin", "missing": []})
        self.assertEqual(res["counts"], {"pass": 1, "fail": 0, "error": 0, "unverified": 0, "not reached": 0})
        self.assertEqual((self.p.testbeds / ".instances" / ".gitignore").read_text(), "*\n")

    def test_tags_select_the_demo_pass_scenarios(self):  # CLI --tags demo-pass -> 0
        r, res = self.run_tb("--tags", "demo-pass")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(s["id"] for s in res["scenarios"]),
                         ["include-two-roles", "kill-restart", "parallel-send", "two-actors"])
        self.assertEqual([x["before"] for x in manifest_of(res)["resets"]], [s["id"] for s in res["scenarios"]][1:])

    def test_http_failures_and_setup_phase(self):  # SRF http mismatch / refused / 64 KB cap, TML setup fail
        def dead(d):           # a second http surface gets its own port; nothing listens there
            d["components"]["backend"]["surfaces"].update(dead={"type": "http"})
            d["components"]["backend"]["ready"]["http"] = {"surface": "api", "path": "/health"}

        self.p.edit_template("chat", dead)
        self.scenario("x/h-mismatch.json", [{"component": "backend", "surface": "api",
                                             "request": {"method": "GET", "path": "/bytes", "query": {"n": 100000}},
                                             "expect": {"status": 418}}, HEALTH])
        self.scenario("x/h-refused.json", [{"component": "backend", "surface": "dead",
                                            "request": {"method": "GET", "path": "/health"}}])
        self.scenario("x/setupfail.json", [HEALTH], setup=[dict(HEALTH, expect={"status": 418})])
        r, res = self.run_tb("--scenario", "h-mismatch", "--scenario", "h-refused", "--scenario", "setupfail")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        by = {s["id"]: s for s in res["scenarios"]}
        self.assertEqual({k: v["verdict"] for k, v in by.items()},
                         {"h-mismatch": "fail", "h-refused": "error", "setupfail": "fail"})
        st = self.steps(res, "h-mismatch")
        self.assertEqual(st["step.1"]["reason"], "status: expected 418, got 200")
        self.assertEqual(st["step.2"]["verdict"], "not reached")
        ev = json.loads((Path(res["paths"]["run"]) / st["step.1"]["evidence"][0]).read_text())
        body = ev["response"]["body"]
        self.assertTrue(body.endswith("[truncated: 100000 bytes in total]"), body[-80:])
        self.assertLessEqual(len(body), 64 * 1024 + 100)
        refused = self.steps(res, "h-refused")["step.1"]
        self.assertEqual(refused["verdict"], "error")
        self.assertIn("connection failed", refused["reason"])
        self.assertEqual(len(by["h-refused"]["attempts"]), 1)
        sf = self.steps(res, "setupfail")
        self.assertEqual((sf["setup.1"]["verdict"], sf["setup.1"]["phase"]), ("fail", "setup"))
        self.assertEqual(sf["step.1"]["verdict"], "not reached")

    def test_sql_runtime_containment_and_lock(self):  # SRF sql containment (S-3), locked DB (AC-7)
        outside = self.p.root.parent / "out.db"
        import sqlite3
        sqlite3.connect(str(outside)).close()
        self.p.edit_template("chat", lambda d: d["components"]["backend"]["surfaces"].update(
            link={"type": "sql", "path": "${dir:backend}/link.db"},
            inst={"type": "sql", "path": "${dir:backend}/../../instance.json"}))
        q = {"expect": {"query": "select 1", "equals": 1}}
        self.scenario("x/sql-link.json", [
            {"component": "backend", "surface": "sh", "run": ["ln", "-s", str(outside), "${dir:backend}/link.db"]},
            dict(q, component="backend", surface="link")])
        self.scenario("x/sql-inst.json", [dict(q, component="backend", surface="inst")])
        self.scenario("x/sql-lock.json", [{"parallel": {
            "holder": [{"component": "backend", "surface": "sh", "run": [
                "python3", "-c", "import sqlite3, sys, time; c = sqlite3.connect(sys.argv[1], isolation_level=None); "
                                 "c.execute('begin exclusive'); time.sleep(2)", "${dir:backend}/chat.db"]}],
            "writer": [{"component": "backend", "surface": "sh", "run": ["sleep", "0.7"]},
                       {"component": "backend", "surface": "db", "timeout": "200ms",
                        "exec": {"sql": "insert into messages (author, text) values ('a', 'b')"}}]}}])
        r, res = self.run_tb("--scenario", "sql-link", "--scenario", "sql-inst", "--scenario", "sql-lock")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        link = self.steps(res, "sql-link")["step.2"]
        self.assertEqual(link["verdict"], "error")
        self.assertIn("lies outside the instance and project directories", link["reason"])
        inst = self.steps(res, "sql-inst")["step.1"]
        self.assertEqual(inst["verdict"], "error")
        self.assertIn("only the component data directories", inst["reason"])
        lock = self.steps(res, "sql-lock")
        self.assertEqual(lock["step.1.holder.1"]["verdict"], "pass")
        self.assertEqual(lock["step.1.writer.2"]["verdict"], "error")
        self.assertIn("locked", lock["step.1.writer.2"]["reason"])
        self.assertEqual(outside.stat().st_size, 0)

    def test_kill_restart_identity_and_window(self):  # CND-01 identity, INV kill/restart window ignored
        # "chat listening" is written by every start: inside the kill/restart window it must not be a suspect.
        self.p.edit_template("chat", lambda d: d["components"]["backend"]["invariants"].update(log_errors="chat listening"))
        r = self.p.cli("up", "chat")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        iid = r.stdout.strip()
        before = self.p.instance(iid)["components"]["backend"]
        r, res = self.run_tb("--instance", iid, "--scenario", "kill-restart")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(res["suspects"], [])
        after = self.p.instance(iid)["components"]["backend"]
        self.assertNotEqual((before["pgid"], before["start"]), (after["pgid"], after["start"]))
        self.assertEqual(tb.proc_start(after["pgid"]), after["start"])
        self.assertNotEqual(tb.proc_start(before["pgid"]), before["start"])
        log = (self.p.instances_dir / iid / "logs" / "backend.log").read_text()
        self.assertEqual(log.count("chat listening"), 2, "the pattern really was logged in the window")

    def test_dependents_restart_on_reset(self):  # RST dependents restarted (A6)
        self.p.edit_template("chat", lambda d: d["components"].update(worker={
            "type": "worker", "links": ["backend"], "reset": "none",
            "source": {"process": {"cmd": ["python3", "-c", "import time; time.sleep(600)"]}}}))
        self.scenario("x/d1.json", [HEALTH])
        self.scenario("x/d2.json", [HEALTH])
        r, res = self.run_tb("--scenario", "d1", "--scenario", "d2")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        trace = manifest_of(res)["resets"][0]["trace"]
        self.assertNotIn("wipe worker", trace)
        for a, b in (("stop worker", "stop backend"), ("stop backend", "wipe backend"),
                     ("start backend", "start worker")):
            self.assertLess(trace.index(a), trace.index(b), trace)


class TestSpySurface(TestbedCase):
    """RST surface.open()/reset()/close() around up, a reset, a restart step and teardown (A-2)."""

    def test_open_reset_close_calls(self):
        calls = []

        class Spy(tb.HttpSurface):
            def open(self, tb_, roles):
                calls.append(("open", self.component, self.name, sorted(roles)))

            def reset(self):
                calls.append(("reset", self.component, self.name))

            def close(self):
                calls.append(("close", self.component, self.name))

        self.p.write_scenario("chat", "x/s1.json", {"schema": 1, "id": "s1", "testbed": "chat", "steps": [HEALTH]})
        self.p.write_scenario("chat", "x/s2.json", {"schema": 1, "id": "s2", "testbed": "chat",
                                                    "steps": [{"restart": "backend"}, HEALTH]})
        with mock.patch.dict(tb.SURFACE_TYPES, {"http": Spy}):
            rc, out, err = run_in_process(self.p, ["run", "chat", "--scenario", "s1", "--scenario", "s2"])
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(calls, [("open", "backend", "api", ["alice", "bob"]), ("reset", "backend", "api"),
                                 ("reset", "backend", "api"), ("close", "backend", "api")])


class TestRedactionEndToEnd(RunCase):
    """RED-08 (secret capture), RED-06 (headers in evidence), RED-09 (traceback), EVD e2e redaction,
    EVD-02 (failed attempt log excerpt <= 64 KB)."""

    def test_no_secret_in_any_output(self):
        self.scenario("x/leak.json", [
            {"actor": "alice", "surface": "api", "request": {"method": "GET", "path": "/echo-secret",
             "headers": {"Authorization": "Bearer ${actor.token}", "Cookie": "c=${actor.token}"}},
             "expect": {"status": 418}}], setup=[{"include": "common/login.json", "as": "alice"}])
        r, res = self.run_tb("--scenario", "leak", "--keep")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        iid = res["instance"]
        import sqlite3
        conn = sqlite3.connect(str(self.p.instances_dir / iid / "data" / "backend" / "chat.db"))
        tokens = [t for (t,) in conn.execute("select token from tokens")]
        conn.close()
        self.assertTrue(tokens)                          # the reset before the retry wiped attempt 1's token
        raw_log = (self.p.instances_dir / iid / "logs" / "backend.log").read_text()
        self.assertIn(SECRET, raw_log)      # documented exception: the raw instance log of a kept instance
        forms = secret_forms(SECRET) + [f for t in tokens for f in secret_forms(t)]
        files = [f for f in (self.p.testbeds / "runs").rglob("*") if f.is_file()]
        self.assertTrue(any(f.name == "http.json" for f in files) and any(f.suffix == ".log" for f in files))
        for f in files + ["<stdout>", "<stderr>"]:
            text = r.stdout if f == "<stdout>" else r.stderr if f == "<stderr>" else f.read_bytes().decode("utf-8", "replace")
            for form in forms:
                self.assertNotIn(form, text, "%r leaked into %s" % (form, f))
        st = self.steps(res, "leak")
        ev = json.loads((Path(res["paths"]["run"]) / st["step.1"]["evidence"][0]).read_text())
        self.assertEqual(ev["request"]["headers"]["Authorization"], "[MASKED]")
        self.assertEqual(ev["request"]["headers"]["Cookie"], "[MASKED]")
        self.assertIn(["Set-Cookie", "[MASKED]"], ev["response"]["headers"])
        self.assertIn("[REDACTED:CHAT_SECRET]", ev["response"]["body"])
        excerpt = Path(res["paths"]["run"]) / "leak" / "attempt-1" / "logs" / "backend.log"
        self.assertIn("echo-secret: [REDACTED:CHAT_SECRET]", excerpt.read_text())
        self.assertLessEqual(excerpt.stat().st_size, 64 * 1024 + 1024)

    def test_traceback_is_redacted(self):  # RED-09 (S-5)
        def boom(runner):
            raise RuntimeError("deep failure carrying %s" % SECRET)

        with mock.patch.object(tb.Runner, "run_scenarios", boom):
            rc, out, err = run_in_process(self.p, ["run", "chat", "--scenario", "two-actors"])
        self.assertEqual(rc, 2, out + err)
        self.assertIn("Traceback", err)
        self.assertIn("RuntimeError: deep failure carrying [REDACTED:CHAT_SECRET]", err)
        for form in secret_forms(SECRET):
            self.assertNotIn(form, out + err)
        self.assertEqual(self.p.instances(), [])


class TestHarness(unittest.TestCase):
    """HRN: the agent's Bash command that runs the runner passes secrets-guard.py and git-guard.py."""

    COMMANDS = [
        "python3 plugins/v1rus-core/scripts/v1rus-testbed run chat --scenario two-actors --var text=hi --keep",
        "plugins/v1rus-core/scripts/v1rus-testbed up chat --label dev && plugins/v1rus-core/scripts/v1rus-testbed status",
        "${CLAUDE_PLUGIN_ROOT}/scripts/v1rus-testbed down --all --project /tmp/proj",
        "python3 plugins/v1rus-core/scripts/v1rus-testbed validate chat --path .claude/testbeds/chat",
    ]

    def hook(self, name, command):
        hook = ROOT / "plugins" / "v1rus-core" / "hooks" / name
        env = {k: v for k, v in os.environ.items() if k not in ("V1RUS_ALLOW_PROTECTED_BRANCH", "CLAUDE_PROJECT_DIR")}
        event = {"session_id": "s", "tool_name": "Bash", "cwd": str(ROOT), "tool_input": {"command": command}}
        return subprocess.run([sys.executable, str(hook)], input=json.dumps(event), capture_output=True, text=True,
                              env=env, timeout=30)

    def test_runner_commands_pass_both_guards(self):
        for command in self.COMMANDS:
            for name in ("secrets-guard.py", "git-guard.py"):
                with self.subTest(hook=name, command=command):
                    r = self.hook(name, command)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertNotIn("BLOCKED", r.stderr)


# =========================================================================== review fixes (quality phase)
#
# One regression test per finding id: C1-C5 correctness, S1-S8 security, P1-P8 performance.


class FakeLogTb:
    """Just enough of a Testbed for LogWatch / LogScanner: one component `c` with a real log file."""

    def __init__(self, path, settle="500ms"):
        self.path = path
        self.comps = {"c": {"invariants": {"settle": settle}}}
        self.ctx = types.SimpleNamespace(cancel=threading.Event())

    def source(self, c):
        return types.SimpleNamespace(capabilities=frozenset({"logs"}))

    def log_size(self, c):
        try:
            return os.path.getsize(self.path)
        except OSError:
            return 0

    def log_bytes(self, c, offset, n=-1):
        with open(self.path, "rb") as f:
            f.seek(offset or 0)
            return f.read(n)

    def append(self, text):
        with open(self.path, "a") as f:
            f.write(text)


class TestReviewUnits(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def redactor(self):
        r = tb.Redactor()
        r.add(SECRET, "S")
        return r

    def test_not_reached_is_never_a_pass(self):  # C1
        self.assertEqual(tb.run_exit(["pass", "not reached"]), tb.EXIT_ERROR)
        self.assertEqual(tb.run_exit(["unverified", "not reached"]), tb.EXIT_ERROR)
        self.assertEqual(tb.run_exit(["fail", "not reached"]), tb.EXIT_FAIL)

    def test_lane_include_captures_stay_in_the_lane_until_the_join(self):  # C3
        sr = object.__new__(tb.ScenarioRun)
        sr.vars, sr.unverified, sr.lock, sr.tb, sr.run, sr.log_start = {}, {}, threading.Lock(), None, {}, {}
        sr.role_vars = {"alice": {"name": "alice"}, "bob": {"name": "bob"}}
        sr.ctx = tb.Ctx(self.tmp)
        sr.R = types.SimpleNamespace(cli_vars={})
        top = tb.Frame("steps", "step", tb.Flow())

        def lane(name):
            return top.child(prefix="step.1." + name, lane=name, flow=tb.Flow(), actor=name,
                             locals_=({"vars": {}, "unverified": {}, "roles": {}},))

        la, lb = lane("alice"), lane("bob")
        inc = la.child(include_as="alice")
        sr.apply_captures(tb.StepResult("pass", captures={"token": {"value": "T-1", "secret": False}}), inc)
        self.assertNotIn("token", sr.role_vars["alice"])                    # shared state untouched
        self.assertEqual(sr.scope(inc, "alice").get("actor.token"), "T-1")  # its own lane sees it
        with self.assertRaises(tb.Undefined):
            sr.scope(lb, "bob").get("role.alice.token")                     # the other lane does not
        sr.unverify_captures({"capture": {"other": "status"}}, inc, "x: unverified")
        self.assertNotIn("role:alice.other", sr.unverified)
        sr.join_lane(top, la)
        sr.join_lane(top, lb)
        self.assertEqual(sr.role_vars["alice"]["token"], "T-1")
        self.assertEqual(sr.scope(top, None).get("role.alice.token"), "T-1")
        self.assertIn("role:alice.other", sr.unverified)

    def test_short_reasons_redact_before_the_cut(self):  # S3
        r = self.redactor()
        got = "g" * 195 + SECRET + "tail"
        problems = tb.http_expect(200, [], json.dumps({"a": got}).encode(), {"json": [{"path": "a", "equals": "x"}]}, r)
        text = "; ".join(problems)
        self.assertIn("[REDACTED:S]", text)
        self.assertNotIn(SECRET[:6], text)
        self.assertNotIn(SECRET[:6], tb.short(got, r))
        self.assertNotIn(SECRET[:6], "; ".join(tb.sql_expect(["a"], [[got]], {"equals": "x"}, r)))

    def test_cap_scans_a_window_only(self):  # P5
        r = self.redactor()
        seen = []
        pieces = r._pieces
        r._pieces = lambda text: (seen.append(len(text)), pieces(text))[1]
        out, truncated = r.cap(b"x" * (8 * 1024 * 1024), 1000)
        self.assertTrue(truncated)
        self.assertEqual(len(out), 1000)
        self.assertLessEqual(max(seen), 4 * (1000 + r.max_len))
        out, truncated = r.cap("y" * 995 + SECRET + "z" * (4 * 1024 * 1024), 1000)
        self.assertTrue(truncated)
        self.assertTrue(out.endswith("[REDACTED:S]"), out[-40:])
        self.assertEqual(r.cap("short " + SECRET, 1000), ("short [REDACTED:S]", False))

    def test_evidence_redacts_once(self):  # P5
        r = self.redactor()
        ev = tb.Evidence(self.tmp, r)
        with mock.patch.object(r, "redact_obj", side_effect=AssertionError("second redaction pass")):
            rel = ev.write(self.tmp, "x.json", {"k": "a " + SECRET, SECRET: [SECRET.encode()]})
        text = (Path(self.tmp) / rel).read_text()
        self.assertNotIn(SECRET[:6], text)
        self.assertEqual(text.count("[REDACTED:S]"), 3)

    def test_sqlite_attach_and_vacuum_into_are_denied(self):  # S2
        import sqlite3
        db = os.path.join(self.tmp, "a.db")
        sqlite3.connect(db).execute("create table t (x)").connection.close()
        for mode in ("rw", "ro"):
            conn = tb.sqlite_connect(db, mode, 1.0)
            try:
                for sql in ("attach '%s' as x" % os.path.join(self.tmp, "att-%s.db" % mode),
                            "vacuum into '%s'" % os.path.join(self.tmp, "copy-%s.db" % mode)):
                    with self.subTest(mode=mode, sql=sql), self.assertRaises(sqlite3.DatabaseError):
                        conn.execute(sql)
                if mode == "rw":
                    conn.execute("vacuum")              # the plain form has no file of its own: allowed
            finally:
                conn.close()
        self.assertEqual(sorted(os.listdir(self.tmp)), ["a.db"])

    def test_shell_constructs_that_reevaluate_values(self):  # S7
        for cmd in ("echo $((${x} + 1))", "((${x} > 1)) && echo y", "[[ ${x} -eq 1 ]] && echo y",
                    "let y=${x}", "eval echo ${x}", 'echo "$((1 + ${x}))"', "true; eval \"echo ${x}\""):
            with self.subTest(cmd=cmd), self.assertRaises(tb.SubstError):
                tb.shell_cmd(cmd)
        for cmd in ("echo $((1 + 2)) ${x}", "echo a; let y=1; echo ${x}", 'echo "let ${x}"', "test ${x} = 1",
                    "[ ${x} = 1 ] && echo y", "x=$(echo ${x})"):
            with self.subTest(cmd=cmd):
                tb.shell_cmd(cmd)

    def test_inline_code_detection(self):  # S1
        hits = [["sh", "-c", "echo ${x}"], "bash -c 'echo ${x}'", ["bash", "-lc", "echo ${x}"],
                ["/bin/sh", "-e", "-c", "echo ${x}"], ["zsh", "-o", "pipefail", "-c", "${x}"],
                ["python3", "-c", "print(${x})"], ["python3.11", "-W", "ignore", "-c", "${x}"],
                ["node", "-e", "${x}"], ["node", "--eval", "${x}"], ["perl", "-e", "print ${x}"], ["perl", "-e${x}"],
                ["ruby", "-e", "${x}"], ["env", "A=1", "sh", "-c", "${x}"], ["dash", "-c", "x${x}"]]
        for cmd in hits:
            with self.subTest(cmd=cmd):
                self.assertIn('"shell": true', tb.inline_script_problem(cmd) or "")
        safe = [["sh", "-c", 'echo "$1"', "sh", "${x}"], ["python3", "-c", "import sys; print(sys.argv[1])", "${x}"],
                ["python3", "script.py", "-c", "${x}"], ["python3", "-m", "pytest", "-c", "${x}"], ["echo", "${x}"],
                ["sh", "script.sh", "${x}"], "echo ${x}"]
        for cmd in safe:
            with self.subTest(cmd=cmd):
                self.assertIsNone(tb.inline_script_problem(cmd))

    def test_inline_code_behind_wrappers_and_option_clusters(self):  # S1, re-review
        hits = [["env", "-u", "HOME", "sh", "-c", "echo ${x}"], ["env", "-S", "sh -c 'echo ${x}'"],
                ["env", "--split-string=sh -c 'echo ${x}'"], ["/usr/bin/env", "-i", "sh", "-c", "echo ${x}"],
                ["busybox", "sh", "-c", "echo ${x}"], ["timeout", "5", "sh", "-c", "echo ${x}"],
                ["nice", "-n", "5", "sh", "-c", "echo ${x}"], ["stdbuf", "-oL", "sh", "-c", "echo ${x}"],
                ["xargs", "-0", "sh", "-c", "echo ${x}"], "docker compose exec db sh -c 'psql -c \"select ${x}\"'",
                ["docker", "run", "--rm", "alpine", "sh", "-c", "echo ${x}"],
                ["kubectl", "exec", "pod", "--", "sh", "-c", "echo ${x}"],
                ["bash", "--rcfile", "/dev/null", "-c", "echo ${x}"], ["bash", "-O", "extglob", "-c", "echo ${x}"],
                ["bash", "-c", "--", "echo ${x}"], ["python3", "-I", "-c", "print('${x}')"],
                ["python3", "-Ic", "print('${x}')"], ["python3", "-X", "dev", "-c", "print('${x}')"],
                ["node", "-pe", "'${x}'"], ["node", "--eval=console.log('${x}')"], ["node", "--print", "'${x}'"],
                ["node", "--require", "m", "-e", "console.log('${x}')"], ["node", "-r", "m", "-e", "'${x}'"],
                ["perl", "-Mfeature=say", "-e", "say '${x}'"], ["perl", "-ne", "print '${x}'"],
                ["perl", "-l", "-e", "print '${x}'"], ["ruby", "-rjson", "-e", "p '${x}'"],
                ["ruby", "-r", "json", "-e", "p '${x}'"], ["sh", "-c", "exec \"$@\"", "_", "python3", "-c", "${x}"]]
        for cmd in hits:
            with self.subTest(cmd=cmd):
                msg = tb.inline_script_problem(cmd) or ""
                self.assertIn("placeholder ${x}", msg)
                self.assertIn("sh -c 'echo \"$1\"' _ ${x}", msg)          # the hint shows the safe form
        safe = [["sh", "-c", 'echo "$1"', "_", "${x}"], ["timeout", "5", "sh", "-c", 'echo "$1"', "_", "${x}"],
                ["perl", "-Mfeature=say", "script.pl", "${x}"], ["perl", "-pi.bak", "file", "${x}"],
                ["node", "-r", "${x}", "app.js"], ["node", "app.js", "-e", "${x}"], ["ruby", "-I", "lib", "app.rb", "${x}"],
                ["env", "-S", "sh script.sh ${x}"], ["bash", "-o", "pipefail", "script.sh", "${x}"],
                # documented as not checked: programs whose own argument is code
                ["awk", "BEGIN{print \"${x}\"}"], ["psql", "-c", "select '${x}'"], ["jq", ".${x}"]]
        for cmd in safe:
            with self.subTest(cmd=cmd):
                self.assertIsNone(tb.inline_script_problem(cmd))

    def test_shell_form_checks_inline_code_per_simple_command(self):  # S1, re-review
        for cmd in ('sh -c "echo ${x}"', 'docker compose exec db sh -c "psql -c \\"select ${x}\\""',
                    'echo a; bash -lc "echo ${x}"', 'true && python3 -c "print(${x})" | cat',
                    'y=$(sh -c "echo ${x}")', 'echo `sh -c "echo ${x}"`', 'echo a\ntimeout 5 sh -c "x${x}"'):
            with self.subTest(cmd=cmd), self.assertRaises(tb.SubstError) as cm:
                tb.shell_cmd(cmd)
            self.assertIn("sh -c 'echo \"$1\"' _ ${x}", str(cm.exception))
        for cmd in ("sh -c 'echo \"$1\"' _ ${x}", 'python3 -c "import sys; print(sys.argv[1])" ${x}',
                    'echo "sh -c ${x}"', "echo ${x} | sh -c 'cat'"):
            with self.subTest(cmd=cmd):
                tb.shell_cmd(cmd)
        cmd, env = tb.shell_cmd("sh -c 'echo \"$1\"' _ ${x}", tb.Scope(tb.STEP_NS, vars={"x": "$(id)"}))
        out = subprocess.run(["/bin/sh", "-c", cmd], env=dict(env, PATH=os.environ["PATH"]), capture_output=True,
                             text=True, check=True).stdout
        self.assertEqual(out, "$(id)\n")                                    # the safe form keeps the value data

    def test_more_shell_arithmetic_forms(self):  # S7, re-review
        for cmd in ("echo $[ ${x} + 1 ]", 'echo "$[${x}]"', "echo `let n=${x}`", "declare -i n=${x}",
                    "typeset -i n=${x}", "f() { local -ri n=${x}; }", "declare -r -i n=${x}",
                    "[[ ${x} -eq 1 ]]", '[[ "${x}" -gt 1 ]]', "[[ 1 -le ${x} ]]", "[[ -v arr[${x}] ]]"):
            with self.subTest(cmd=cmd), self.assertRaises(tb.SubstError):
                tb.shell_cmd(cmd)
        for cmd in ('[[ -n "${x}" ]]', '[[ "${x}" == ok ]] && echo y', "[[ ${x} = a* ]]", "[[ -z ${x} ]]",
                    "declare -r n=${x}", "echo $[1] ${x}", 'echo "declare -i ${x}"'):
            with self.subTest(cmd=cmd):
                tb.shell_cmd(cmd)

    def test_only_secret_urls_register_query_values(self):  # S4, re-review
        r = tb.Redactor()
        inst = types.SimpleNamespace(
            load_secrets=lambda: ({}, {"DB_URL": "https://u:pw-Secret-1@db/?token=tok-Secret-2"}),
            data={"vars": {"api": "https://u2:pw-var-3@api/?region=us-east-1"},
                  "components": {"b": {"urls": {"api": "https://api/?region=us-east-1"}}}})
        tb.load_redaction(types.SimpleNamespace(redactor=r), inst)
        self.assertEqual(r.redact("pw-Secret-1 tok-Secret-2 region=us-east-1"),
                         "[REDACTED:DB_URL] [REDACTED:DB_URL] region=us-east-1")
        r2 = tb.Redactor()
        s = tb.Scope(frozenset({"env", "var"}), cli_vars={"api": "https://h/?region=eu-west-2"}, redactor=r2,
                     environ={"HOOK": "https://h/?sig=sig-Secret-4"})
        s.get("var:api")
        s.get("env:HOOK")
        self.assertEqual(r2.redact("eu-west-2 sig-Secret-4"), "eu-west-2 [REDACTED:HOOK]")

    def test_instances_dir_is_ignored_by_ripgrep_too(self):  # S guard, re-review
        loc = tb.Locations(self.tmp)
        loc.ensure_instances()
        for name in (".gitignore", ".ignore", ".rgignore"):
            with open(os.path.join(loc.instances, name)) as f:
                self.assertEqual(f.read(), "*\n", name)
        self.assertEqual(tb.list_instances(loc), [])

    def test_flaky_ledger_is_capped(self):  # P8
        ledger = tb.FlakyLedger(self.tmp)
        self.assertEqual(tb.FlakyLedger.KEEP, 500)
        with mock.patch.object(tb.FlakyLedger, "KEEP", 3):
            for i in range(5):
                ledger.append({"scenario": "s", "testbed": "t", "run_id": str(i)})
        self.assertEqual([e["run_id"] for e in ledger.entries()], ["2", "3", "4"])

    def test_url_userinfo_and_query_values(self):  # S4
        self.assertEqual(tb.strip_userinfo("http://u:pw@h:1/x?q=1"), "http://h:1/x?q=1")
        self.assertEqual(tb.strip_userinfo("not a url"), "not a url")
        r = tb.Redactor()
        tb.register_url_parts(r, "https://u:pw-Secret-1@h/?token=tok-Secret-2&a=1", "U")
        self.assertEqual(r.redact("pw-Secret-1 tok-Secret-2 a=1"), "[REDACTED:U] [REDACTED:U] a=1")
        self.assertEqual(r.warnings, [])                    # a short query value is skipped silently

    def test_secret_paths_are_case_blind(self):  # S6
        self.assertTrue(tb.secret_path_hit("cfg/SECRETS/x"))
        self.assertTrue(tb.secret_path_hit("Credentials.JSON"))
        self.assertTrue(tb.secret_path_hit("p/.claude/testbeds/.instances/x-1/compose.env"))

    def test_log_watch_waits_for_quiet_not_the_settle(self):  # P1
        fake = FakeLogTb(os.path.join(self.tmp, "c.log"))
        fake.append("start\n")
        w = tb.LogWatch(fake)
        before = w.sizes()
        fake.append("GET /ok\n")
        t0 = time.monotonic()
        self.assertEqual(w.check(before), [])
        self.assertLess(time.monotonic() - t0, 0.3 * SLOW)    # one quiet poll, not 500 ms
        before = w.sizes()
        fake.append("FATAL: par")                          # a line still being written
        threading.Timer(0.15, fake.append, args=("tial\n",)).start()
        t0 = time.monotonic()
        hits = w.check(before)
        self.assertGreaterEqual(time.monotonic() - t0, 0.14)
        self.assertEqual([h[1] for h in hits], ["FATAL: partial"])

    def test_log_watch_settle_is_the_upper_bound(self):  # P1
        fake = FakeLogTb(os.path.join(self.tmp, "c.log"), settle="200ms")
        fake.append("start\n")
        w = tb.LogWatch(fake)
        before = w.sizes()
        stop = threading.Event()

        def chatter():
            while not stop.wait(0.005):
                fake.append("x\n")

        t = threading.Thread(target=chatter)
        t.start()
        try:
            time.sleep(0.02)
            t0 = time.monotonic()
            w.check(before)
            elapsed = time.monotonic() - t0
        finally:
            stop.set()
            t.join()
        self.assertGreaterEqual(elapsed, 0.19)
        self.assertLess(elapsed, 0.6 * SLOW)

    def test_a_line_after_the_quiet_point_belongs_to_the_next_check(self):  # P1 attribution
        fake = FakeLogTb(os.path.join(self.tmp, "c.log"))
        fake.append("start\n")
        w = tb.LogWatch(fake)
        before = w.sizes()
        fake.append("FATAL: mine\n")
        quiet = w.quiet

        def late(grown, sizes):
            end = quiet(grown, sizes)
            fake.append("FATAL: next step\n")             # logged after the window was fixed
            return end

        with mock.patch.object(w, "quiet", late):
            self.assertEqual([h[1] for h in w.check(before)], ["FATAL: mine"])
        self.assertEqual([h[1] for h in w.check()], ["FATAL: next step"])

    def test_log_scanner_reads_only_new_bytes(self):  # P6
        fake = FakeLogTb(os.path.join(self.tmp, "c.log"))
        fake.append("old FATAL\n")
        sc = tb.LogScanner(fake, "c", fake.log_size("c"))
        self.assertFalse(sc.search("FATAL"))               # before the window start
        fake.append("abc FA")
        self.assertFalse(sc.search("FATAL"))
        fake.append("TAL\n")
        self.assertTrue(sc.search("FATAL"))                # the partial line is carried over
        reads = []
        orig = fake.log_bytes
        fake.log_bytes = lambda c, off, n=-1: (reads.append(off), orig(c, off, n))[1]
        sc.search("nope")
        self.assertEqual(reads, [fake.log_size("c")])      # nothing old is read again

    def test_snapshot_log_reads_the_tail_window(self):  # P6
        r = self.redactor()
        ev = tb.Evidence(self.tmp, r)
        log = os.path.join(self.tmp, "c.log")
        with open(log, "w") as f:
            f.write("a" * (3 * 1024 * 1024) + SECRET + "\nend\n")
        fake = types.SimpleNamespace(inst=types.SimpleNamespace(log_path=lambda c: log))
        real_open = open
        sizes = []

        class Spy:
            def __init__(self, f):
                self.f = f

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self.f.close()

            def seek(self, pos):
                self.f.seek(pos)

            def read(self, *a):
                data = self.f.read(*a)
                sizes.append(len(data))
                return data

        with mock.patch("builtins.open", lambda p, m="r", *a, **k: Spy(real_open(p, m, *a, **k)) if p == log
                        else real_open(p, m, *a, **k)):
            rel = ev.snapshot_log(self.tmp, fake, "c", 0)
        self.assertLessEqual(max(sizes), 64 * 1024 + 4 * r.max_len)
        text = (Path(self.tmp) / rel).read_text()
        self.assertTrue(text.endswith("[REDACTED:S]\nend\n"))


class TestReviewValidate(TestbedCase):
    def scen(self, steps, rel="x/s.json", **extra):
        obj = {"schema": 1, "id": Path(rel).stem, "testbed": "chat", "steps": steps}
        obj.update(extra)
        self.p.write_scenario("chat", rel, obj)

    def test_placeholder_in_inline_code_is_rejected(self):  # S1
        sh = {"component": "backend", "surface": "sh"}
        self.scen([dict(sh, run=["sh", "-c", "echo ${x}"]), dict(sh, run="bash -c 'echo ${x}'"),
                   dict(sh, run=["python3", "-c", "print('${x}')"]),
                   dict(sh, run=["sh", "-c", 'echo "$1"', "sh", "${x}"]), dict(sh, shell=True, run="echo ${x}")],
                  vars={"x": "1"})
        r = self.p.validate("chat")
        self.assertEqual(r.returncode, 4, r.stdout)
        for i, prog in ((0, "sh"), (1, "bash"), (2, "python3")):
            self.assertIn("steps.%d.run: placeholder ${x} inside the code %s runs" % (i, prog), r.stdout)
        self.assertNotIn("steps.3.run", r.stdout)
        self.assertNotIn("steps.4.run", r.stdout)
        self.assertIn('use "shell": true', r.stdout)

        os.unlink(str(self.p.testbeds / "chat" / "scenarios" / "x" / "s.json"))
        self.p.edit_template("chat", lambda d: d["components"]["backend"]["source"]["process"].update(
            cmd=["sh", "-c", "exec python3 chat.py --port ${port:backend.api}"]))
        r = self.p.validate("chat")
        self.assertEqual(r.returncode, 4, r.stdout)
        self.assertIn("source.process.cmd: placeholder ${port:backend.api} inside the code sh runs", r.stdout)
        self.assertIn("through the component env", r.stdout)

    def test_duplicate_step_names_are_rejected(self):  # C2
        api = {"component": "backend", "surface": "api", "request": {"method": "GET", "path": "/health"}}
        lane = {"surface": "api", "request": {"method": "GET", "path": "/health"}}
        self.scen([dict(api, name="a"), dict(api, name="a"), dict(api, name="4"), api,
                   {"parallel": {"alice": [dict(lane, name="l"), dict(lane, name="l")], "bob": [dict(lane, name="l")]}}],
                  setup=[dict(api, name="a")])
        r = self.p.validate("chat")
        self.assertEqual(r.returncode, 4, r.stdout)
        self.assertIn("steps.1.name: duplicate step name 'a' at this level (also steps.0)", r.stdout)
        self.assertIn("steps.3: duplicate step name '4' at this level (also steps.2)", r.stdout)
        self.assertIn("steps.4.parallel.alice.1.name: duplicate step name 'l'", r.stdout)
        self.assertNotIn("parallel.bob", r.stdout)
        self.assertNotIn("setup.0", r.stdout)               # another level: setup.a is not step.a

    def test_shell_reevaluation_is_rejected_at_validate(self):  # S7
        self.scen([{"component": "backend", "surface": "sh", "shell": True, "run": "[[ ${x} -eq 1 ]] && echo y"}],
                  vars={"x": "1"})
        r = self.p.validate("chat")
        self.assertEqual(r.returncode, 4, r.stdout)
        self.assertIn("inside [[ ... ]]", r.stdout)


class TestReviewRun(RunCase):
    def test_unset_env_in_a_role_variable_is_a_testbed_error(self):  # C1
        self.p.edit_template("chat", lambda d: d["roles"]["alice"]["vars"].update(home="${env:V1RUS_TB_UNSET_X}"))
        r, res = self.run_tb("--scenario", "two-actors", env=self.p.env(V1RUS_TB_UNSET_X=None))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertTrue(r.stdout.startswith("ERROR (exit 2)"), r.stdout)
        self.assertEqual(res["verdict"], "ERROR")
        self.assertEqual(res["testbed_error"]["stage"], "seed")
        self.assertIn("V1RUS_TB_UNSET_X is not set", res["testbed_error"]["message"])
        self.assertEqual(res["scenarios"][0]["verdict"], "not reached")
        self.assertIn("ERROR", Path(res["paths"]["report"]).read_text().splitlines()[0])
        self.assertEqual(self.p.instances(), [])

    def test_runner_bugs_end_as_error_with_outputs(self):  # C1 (internal)
        def boom(*a, **k):
            raise RuntimeError("deep failure carrying %s" % SECRET)

        for target in ("run_scenarios", "up"):
            with self.subTest(target=target):
                owner = tb.Runner if target == "run_scenarios" else tb.Testbed
                with mock.patch.object(owner, target, boom):
                    rc, out, err = run_in_process(self.p, ["run", "chat", "--scenario", "two-actors"])
                self.assertEqual(rc, 2, out + err)
                lines = out.splitlines()
                self.assertEqual(len(lines), 3, out)
                self.assertTrue(lines[0].startswith("ERROR (exit 2)"), lines[0])
                res = json.loads(Path(lines[1]).read_text())
                self.assertEqual(res["verdict"], "ERROR")
                self.assertEqual(res["testbed_error"]["stage"], "internal")
                self.assertEqual(res["testbed_error"]["message"],
                                 "RuntimeError: deep failure carrying [REDACTED:CHAT_SECRET]")
                self.assertIn("Traceback", err)
                for form in secret_forms(SECRET):
                    self.assertNotIn(form, out + err)
                self.assertEqual(self.p.instances(), [])

    def test_shell_command_not_found_is_an_error(self):  # C4
        sh = {"component": "backend", "surface": "sh", "shell": True, "run": "no-such-command-v1rus-x"}
        self.scenario("x/nf.json", [dict(sh, expect={"exit": 127}), sh])
        r, res = self.run_tb("--scenario", "nf")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        st = self.steps(res)
        self.assertEqual(st["step.1"]["verdict"], "pass")
        self.assertEqual(st["step.2"]["verdict"], "error")
        self.assertEqual(st["step.2"]["reason"], "command not found / not executable (exit 127)")

    def test_external_url_credentials_never_show(self):  # S4
        port = tb.probe_port()
        svc = subprocess.Popen([sys.executable, str(self.p.root / "service" / "chat.py"), "--port", str(port),
                                "--db", str(self.p.root / "scratch" / "ext.db")],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        url = "http://user-x:pw-Secret-77@127.0.0.1:%d/" % port
        env = self.p.env(CHAT_URL=url)
        try:
            r = self.p.cli("up", "chat-external", env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            iid = r.stdout.strip()
            self.assertEqual(self.p.instance(iid)["components"]["chat"]["urls"]["api"], "http://127.0.0.1:%d" % port)
            st = self.p.cli("status", iid)
            self.assertIn("api=[REDACTED:CHAT_URL]", st.stdout)
            r, res = self.run_tb("--instance", iid, name="chat-external", env=env)
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            texts = [st.stdout, st.stderr, r.stdout, r.stderr] + [
                f.read_text(errors="replace") for f in (self.p.testbeds / "runs").rglob("*") if f.is_file()]
            for t in texts:
                self.assertNotIn("pw-Secret-77", t)
                self.assertNotIn("user-x", t)
                self.assertNotIn("127.0.0.1:%d" % port, t)
            self.assertEqual(self.p.cli("down", iid).returncode, 0)
        finally:
            os.killpg(svc.pid, signal.SIGKILL)
            svc.wait()


class TestReviewCompose(ComposeFakeCase):
    def test_status_asks_docker(self):  # C5
        r = self.p.cli("up", "chat-fake", env=self.env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        iid = r.stdout.strip()
        try:
            self.assertIn("  running", self.p.cli("status", iid, env=self.env()).stdout)
            self.state.write_text("exited")
            self.assertIn("  exited", self.p.cli("status", iid, env=self.env()).stdout)
            no_docker = self.p.cli("status", iid, env=self.env(PATH=str(self.p.bin.parent / "empty")))
            self.assertRegex(no_docker.stdout, r"backend  compose  \S+  \?")
        finally:
            self.assertEqual(self.p.cli("down", iid, env=self.env()).returncode, 0)

    def test_ps_only_after_a_failure_and_config_once(self):  # P2, P3
        logs = {"component": "backend", "surface": "logs"}
        self.scenario("quiet-ps.json", [dict(logs, wait={"regex": "fake log line", "timeout": "3s"})] +
                      [dict(logs, expect={"present": "fake log line"})] * 6, testbed="chat-fake")
        r, res = self.run_tb("--scenario", "quiet-ps", name="chat-fake", env=self.env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        ps = [c for c in self.calls() if c["argv"][7:8] == ["ps"]]
        self.assertLessEqual(len(ps), 3, [c["argv"][7:] for c in self.calls()])   # start + readiness, not per step

        self.log.write_text("")
        r, res = self.run_tb("--scenario", "smoke", name="chat-fake", env=self.env())   # start, then a restart
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        configs = [c for c in self.calls() if c["argv"][7:9] == ["config", "--format"]]
        self.assertEqual(len(configs), 1)
        self.assertIn("publishes port 4242", r.stderr)

        self.p.edit_template("chat-fake", lambda d: d["components"]["backend"]["surfaces"].update(
            st={"type": "files", "root": "."}))
        self.scenario("dead.json", [{"component": "backend", "surface": "st", "path": "docker-state", "write": "exited"},
                                    {"component": "backend", "surface": "api",
                                     "request": {"method": "GET", "path": "/health"}}], testbed="chat-fake")
        r, res = self.run_tb("--scenario", "dead", name="chat-fake", env=self.env())
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("component backend is not running", self.steps(res)["step.2"]["reason"])


class TestCompatMore(unittest.TestCase):
    """CPT 3.10+ APIs, `X | Y` annotations, stdlib-only imports, plugin version and README entry."""

    NEWER_APIS = [r"zip\([^)]*\bstrict\s*=", r"\bprocess_group\s*=", r"\bdatetime\.UTC\b", r"\bdt\.UTC\b", r"\btomllib\b",
                  r"\bExceptionGroup\b", r"except\s*\*", r"\bpairwise\b", r"bisect\.\w+\([^)]*\bkey\s*=",
                  r"dataclass\([^)]*\b(slots|kw_only)\s*=", r"\btyping\.Self\b", r"\bStrEnum\b", r"\bfile_digest\b",
                  r"\bTaskGroup\b", r"\broot_dir\s*=", r"\bautocommit\s*=", r"\borig_argv\b", r"\baiter\(",
                  r"\banext\(", r"\.bit_count\(", r"^\s*match\s+\S.*:\s*$"]
    STDLIB = {"argparse", "base64", "datetime", "errno", "hashlib", "http", "json", "math", "os", "re", "shlex",
              "shutil", "signal", "socket", "sqlite3", "subprocess", "sys", "tempfile", "threading", "time",
              "traceback", "urllib", "fcntl", "uuid", "__future__"}

    def sources(self):
        return [RUNNER, DEMO / "service" / "chat.py"]

    def test_no_newer_stdlib_apis(self):
        import re
        for f in self.sources():
            src = f.read_text(encoding="utf-8")
            for pat in self.NEWER_APIS:
                with self.subTest(file=f.name, api=pat):
                    self.assertIsNone(re.search(pat, src, re.M))

    def test_no_union_annotations_without_future_import(self):
        import ast
        for f in self.sources() + [Path(__file__)]:
            tree = ast.parse(f.read_text(encoding="utf-8"))
            future = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and
                         any(a.name == "annotations" for a in n.names) for n in tree.body)
            anns = []
            for n in ast.walk(tree):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    anns += [a.annotation for a in n.args.args + n.args.kwonlyargs if a.annotation] + \
                        ([n.returns] if n.returns else [])
                elif isinstance(n, ast.AnnAssign):
                    anns.append(n.annotation)
            unions = [a for a in anns if any(isinstance(x, ast.BinOp) and isinstance(x.op, ast.BitOr)
                                             for x in ast.walk(a))]
            with self.subTest(file=f.name):
                self.assertTrue(future or not unions)

    def test_stdlib_only_imports(self):
        import ast
        for f in self.sources():
            tree = ast.parse(f.read_text(encoding="utf-8"))
            names = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    names |= {a.name.split(".")[0] for a in n.names}
                elif isinstance(n, ast.ImportFrom) and n.level == 0:
                    names.add(n.module.split(".")[0])
            with self.subTest(file=f.name):
                self.assertEqual(names - self.STDLIB, set())

    def test_plugin_version_and_readme(self):
        manifest = json.loads((ROOT / "plugins" / "v1rus-core" / ".claude-plugin" / "plugin.json").read_text())
        version = tuple(int(x) for x in manifest["version"].split("."))
        self.assertGreater(version, (6, 6, 0))
        self.assertIn("scripts/v1rus-testbed", (ROOT / "plugins" / "v1rus-core" / "README.md").read_text())


if __name__ == "__main__":
    unittest.main()
