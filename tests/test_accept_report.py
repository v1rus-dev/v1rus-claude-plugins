"""Pictures and pages of v1rus-accept."""

import re
import struct
import unittest
import zlib
from html.parser import HTMLParser

from tests.test_accept import AcceptCase, command, scenario


def png(colour, size=4):
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + bytes(colour) * size for _ in range(size))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


OLD, NEW = png((200, 0, 0)), png((0, 200, 0))


def shot(compare=("before",), **kw):
    return dict({"type": "screenshot", "screen": "main", "compare": list(compare), "proves": "it is green", "fails_if": "it is red"}, **kw)


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags, self.links, self.text = [], [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.links += [v for k, v in attrs if k in ("src", "href")]

    def handle_data(self, data):
        self.text.append(data)


class PictureCase(AcceptCase):
    def picture(self, data, name="screen.png"):
        (self.proj / name).write_bytes(data)

    def begin(self, *checks, capture='cp screen.png "$V1RUS_OUT"', **kw):
        self.picture(OLD)
        if capture:
            self.put(".claude/acceptance.config.json", '{"capture": %s}' % __import__("json").dumps(capture))
        self.commit("old")
        self.start(*checks, **kw)
        if capture:
            self.accept("approve", code=0)

    def row(self, n=0):
        return self.last()["checks"][n]

    def html(self, name="REPORT.html"):
        return (self.home / name).read_text(encoding="utf-8")


class TestPictures(PictureCase):
    def test_a_command_takes_before_and_after(self):
        self.begin([shot()])
        self.picture(NEW)
        self.commit("green")
        self.accept("run", code=3)
        self.accepted()
        files = [x for x in Page(self.html()).links if x.startswith("evidence/")]
        self.assertEqual({(self.home / f).read_bytes() for f in files}, {OLD, NEW})
        self.accept("finish", code=3)

    def test_an_unchanged_screen_is_not_proved(self):
        self.begin([shot()])
        self.work()
        self.assertIn("did not change", self.accept("run", code=1).stdout)

    def test_a_command_that_writes_rubbish_or_nothing(self):
        for command_, why in (('echo x > "$V1RUS_OUT"', "not a picture"), ("true", "no picture"), ("exit 3", "exit 3")):
            with self.subTest(command_):
                self.tearDown()
                self.setUp()
                self.begin([shot([])], capture=command_)
                self.work()
                self.assertIn(why, self.accept("run", code=1).stdout)

    def test_every_state_gets_its_own_picture(self):
        self.begin([shot([], states=["a", "b"], labels={"a": "first one"})], capture='cp "$V1RUS_SCREEN-$V1RUS_STATE.png" "$V1RUS_OUT"')
        self.picture(OLD, "main-a.png")
        self.commit("half")
        self.assertIn("b, after", self.accept("run", code=1).stdout)
        self.picture(NEW, "main-b.png")
        self.commit("both")
        self.accept("run", code=3)
        self.accepted()
        self.assertIn("first one", self.html())

    def test_the_agent_attaches_them_without_a_command(self):
        self.begin([shot()], capture=None)
        old = self.root / "o.png"
        old.write_bytes(OLD)
        new = self.root / "n.png"
        new.write_bytes(NEW)
        self.accept("attach", "AC-1", str(old), "--side", "before", "--note", "old", code=0)
        self.work()
        self.accept("run", code=1)
        self.accept("attach", "AC-1", str(new), "--side", "after", "--note", "new", code=0)
        self.accepted()                            # attached after the run: no second run is needed
        self.accept("finish", code=3)
        self.assertIn("taken by the agent", self.html())

    def test_a_design_is_shown_next_to_the_result(self):
        self.begin([shot(["design"], reference="design/main.png")])
        self.work()
        self.assertIn("no such file", self.accept("run", code=1).stdout)
        self.put("design/x", "")
        self.picture(NEW, "design/main.png")
        self.commit("design")
        self.accept("run", code=3)
        self.accepted()
        self.assertIn(">Design<", self.html())

    def test_bad_checks_are_refused(self):
        for bad in (dict(compare=["after"]), dict(compare=["design"]), dict(states=[]), dict(labels={"x": "y"}), dict(screen="")):
            with self.subTest(bad):
                self.start([dict(shot(), **bad)], freeze=False)
                self.accept("validate", code=4)
                (self.task / "acceptance.json").unlink()


class TestPages(PictureCase):
    EVIL = '<script>alert(1)</script><img src=x onerror=alert(1)> "quoted" javascript:alert(1)'

    def full(self, **verdict):
        self.begin([command(proves=self.EVIL)], [{"type": "manual", "ask": "Look " + self.EVIL, "why": "w"}])
        self.work()
        self.accept("run", code=3)
        self.put("x", "") and (self.proj / "x").unlink()
        self.search(scenario("N-1", scenario=self.EVIL))
        self.search(kind="explore")
        self.accept("run", "--nearby", code=0)
        self.put(".claude/tasks/demo/narrative.json", '{"how": ["<b>bold</b> claim"]}')
        self.accept("record", "full", data=dict({
            "criteria": [{"id": i, "verdict": "confirmed", "evidence": "app.sh:1"} for i in ("AC-1", "AC-2")],
            "nearby": [{"id": "N-1", "verdict": "confirmed", "evidence": "app.sh:1"}], "test_changes": [], "headline": "Works & " + self.EVIL,
            "summary": ["One " + self.EVIL], "tester": {"build": "b", "data": ["d"], "steps": [{"do": "Press " + self.EVIL, "expect": "ok"}]}}, **verdict), code=0)
        self.accept("report", code=0)

    def test_no_script_no_network_everything_escaped(self):
        self.full()
        for name in ("REPORT.html", "TESTER.html"):
            page = Page(self.html(name))
            self.assertFalse({"script", "b"} & set(page.tags) - {"b"} or "script" in page.tags, name)
            self.assertNotIn("onerror=alert(1)>", self.html(name))
            for link in page.links:
                self.assertRegex(link, r"^(evidence/|runs/|#p-|data:image/)")
        self.assertNotIn("<b>bold", self.html())
        self.assertIn("default-src 'none'", self.html().replace("&#x27;", "'"))

    def test_what_waits_is_never_called_checked(self):
        self.full()
        text = " ".join(Page(self.html()).text)
        self.assertNotIn("Nothing is left unverified", text)
        self.assertLess(text.index("What is needed from you"), text.index("How it was proved"))

    def test_the_tester_page_leaves_out_code_and_decisions(self):
        self.full()
        page = self.html("TESTER.html")
        for secret in ("app.sh", "bold", "runs/"):
            self.assertNotIn(secret, page)

    def test_a_blocked_report_has_a_page_too(self):
        self.start([command()])
        self.accept("report", "--blocked", "no <key>", "--question", "May I?", code=0)
        self.assertIn("May I?", self.html())
        self.assertIn("no &lt;key&gt;", self.html())
        self.assertFalse((self.home / "TESTER.html").exists())

    def test_russian_pages_have_no_english_labels(self):
        self.start([command(proves="работает", fails_if="нет")], language="ru")
        self.work()
        self.accept("run", code=0)
        self.accepted()
        text = " ".join(Page(re.sub(r"<style>.*?</style>", "", self.html(), flags=re.S)).text)
        for label in ("Result", "Checked nearby", "Not verified", "exit 0", "Details", "proved"):
            self.assertNotIn(label, text)
        self.assertIn("вывод такой, как ожидался", text)

    def test_the_page_is_needed_to_finish(self):
        self.start([command()])
        self.work()
        self.accept("run", code=0)
        self.accepted()
        (self.home / "REPORT.html").unlink()
        self.accept("finish", code=1)


if __name__ == "__main__":
    unittest.main()
