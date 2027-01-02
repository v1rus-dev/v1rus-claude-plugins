"""Tests for plugins/v1rus-core/scripts/request-words.py and what shows its result: the charter hook, v1rus-look, a mission session, the report."""

import importlib.util
import json
import os
import subprocess
import sys
import unittest

from tests.test_accept import ROOT, AcceptCase, command
from tests.test_look import LOOK

CORE = ROOT / "plugins/v1rus-core"
spec = importlib.util.spec_from_file_location("request_words", CORE / "scripts/request-words.py")
sys.dont_write_bytecode = True
words = importlib.util.module_from_spec(spec)
spec.loader.exec_module(words)

PREAMBLE = "You are working inside Orca, a multi-agent IDE. You are a dispatched worker.\n%s\n=== TASK ===\n" % ("rules of the tool\n" * 300)
BANNER = "Владелец просил «в настройках у компании красную плашку» и включать будет сам.\n\nСделай в карточке компании плашку вверху."


def user(text, **kw):
    return dict({"type": "user", "timestamp": "2026-01-01T10:00:00.000Z", "message": {"content": text}}, **kw)


def agent(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


class TestWords(AcceptCase):
    def log(self, *rows):
        self.put("log.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), base=self.root)
        return str(self.root / "log.jsonl")

    def charter(self, source="compact", **env):
        r = subprocess.run([sys.executable, str(CORE / "hooks/inject-charter.py")], capture_output=True, text=True, timeout=30,
                           env=dict(self.env, CLAUDE_PROJECT_DIR=str(self.proj), **env),
                           input=json.dumps({"hook_event_name": "SessionStart", "source": source, "cwd": str(self.proj), "transcript_path": str(self.root / "log.jsonl")}))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]

    def brief(self):
        def run(*args, data=None):
            r = subprocess.run([sys.executable, str(LOOK)] + list(args), capture_output=True, text=True, env=self.env, input=data, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout
        run("hook", data=json.dumps({"hook_event_name": "SessionStart", "cwd": str(self.proj), "session_id": "s", "transcript_path": str(self.root / "log.jsonl")}))
        return json.loads(run("--project", str(self.proj), "--session", "s", "brief"))

    def test_the_acceptor_gets_the_words_apart_from_the_coordinators_reading(self):
        self.log(user(PREAMBLE + BANNER), agent("Беру в работу: плашка в карточке компании, место выбрал сам."))
        brief = self.brief()
        self.assertEqual(brief["request"], ["в настройках у компании красную плашку"])
        self.assertIn("as the assignment quotes", brief["request_from"])
        self.assertEqual(brief["assignment"], [BANNER])                  # whole, and without the tool's preamble
        self.assertEqual(brief["promise"], ["плашка в карточке компании, место выбрал сам."])

    def test_no_words_of_the_developer_is_said_plainly(self):
        self.log(user(PREAMBLE + "Put a red banner on the company card."), user("──── From: x (status) ────\nSubject: go on"))
        brief = self.brief()
        self.assertEqual(brief["request"], [])
        self.assertIn("nobody", brief["request_from"])
        self.assertEqual(len(brief["assignment"]), 2)

    def test_a_section_wins_over_quotes_and_a_new_assignment_replaces_the_old(self):
        spec_ = "# Task\n## Owner's words (verbatim)\n- «Делай все»\n- «Да»\n\n## Why\nThe owner said \"something else\" once.\n"
        w = words.read(self.log(user(PREAMBLE + BANNER), agent("Беру в работу: старое"), user(PREAMBLE + spec_), user("и поскорее")))
        self.assertEqual((w["quoted"], w["own"], w["promised"]), (["- «Делай все»\n- «Да»"], ["и поскорее"], []))

    def test_the_forms_an_assignment_quotes_them_in(self):
        for text, want in (("Слова владельца: «Делай все»\n\nСделай одну.", "«Делай все»"), ("**Owner's words:** «Do all»\n\nDo one.", "«Do all»"),
                           ("Owner: «Do all»\nMy reading: do one.", "«Do all»"),
                           ("Owner's words: «Do all»\nMy reading: do one.", "«Do all»"), ("Owner's words: «Do\nall»\nMine: one.", "«Do\nall»"),
                           ("Owner's words:\n- Do all\n- Fast\n\nMine: one.", "- Do all\n- Fast"), ("## Слова владельца\n### Первое\nДелай все\n### Второе\nБыстро\n## План\nОдну",
                                                                       "### Первое\nДелай все\n### Второе\nБыстро")):
            self.assertEqual(words.quoted(text), [want])
        self.assertEqual(words.quoted("Owner: team-a\n\nDo one."), [])

    def test_product_texts_are_not_the_developers_words(self):
        self.assertEqual(words.quoted('Кнопка «Включить». Если пользователь написал «нет», покажи "Error". У владельца кабинет «Тест».'), [])

    def test_the_line_and_the_words_survive_a_compaction(self):
        self.log(user("Привет"), user("Делай все"), agent("Смотрю.\n\n**Беру в работу:** все четыре программы, начинаю с первой."), user("ок"),
                 user("а потом кнопку"), user("и ещё"), user("спасибо"), user("Summary: one program", isCompactSummary=True))
        text = self.charter()
        for part in ("> Делай все", "> а потом кнопку", "> все четыре программы, начинаю с первой."):
            self.assertIn(part, text)
        for part in ("Привет", "> ок", "Summary", "<!--"):
            self.assertNotIn(part, text)
        self.assertNotIn("Делай все", self.charter("startup"))
        self.log(user("Привет"))
        self.assertNotIn("The request (from", self.charter())

    def test_long_words_do_not_push_the_charter_out(self):
        self.log(*[user("слово " * 2000)] * 9, agent("Беру в работу: " + "много " * 1000))
        self.assertLess(len(self.charter()), 10000)

    def test_a_promise_lives_until_it_is_reported(self):
        first = "поддерживаем все четыре шаблона 1С"
        chat = [user("Делай обмен"), agent("Беру в работу: %s." % first)]
        for n in range(6):
            chat += [user("ещё %d" % n), agent("Беру в работу: правка %d." % n)]
        self.log(*chat)
        self.assertIn(first, self.charter())
        w = words.read(self.log(*chat, agent("**Не сделано из взятого:**\n\n- два шаблона из четырёх\n- правка 5\n\nОстальное готово.")))
        self.assertEqual(w["open"], ["Не сделано: - два шаблона из четырёх - правка 5"])
        w = words.read(self.log(*chat, agent("Не сделано из взятого: ничего.\nГотово."), agent("Беру в работу: новое")))
        self.assertEqual(w["open"], ["новое"])
        self.assertEqual(words.read(self.log(agent("Беру в работу: а"), agent("Не сделано из взятого: нет тестов на Windows")))["open"], ["Не сделано: нет тестов на Windows"])

    def test_the_opening_of_a_report_settles_the_promises(self):
        table = "Не сделано из взятого:\n\n| Что | Почему |\n|---|:---:|\n| два шаблона из четырёх | нет образцов файлов |\n| правка 5 | не успел |\n\nОстальное готово.\n\n| Файл | Строк |\n|---|---|\n| a | 1 |"
        for said, want in ((table, ["Не сделано: два шаблона из четырёх — нет образцов файлов; правка 5 — не успел"]), (table.replace("взятого:\n\n", "взятого:\n"), ["Не сделано: два шаблона из четырёх — нет образцов файлов; правка 5 — не успел"]),
                           ("Сделано всё. Не проверено: запуск на телефоне.", []), ("**Сделано все.**\n\nТекст", []), ("# Отчёт\n\nСделано всё.", []), ("Everything taken on is done.", []),
                           ("Сделано всё, кроме двух шаблонов.", ["четыре шаблона"]), ("Первый шаблон.\nСделано всё.", ["четыре шаблона"])):
            self.assertEqual(words.read(self.log(agent("Беру в работу: четыре шаблона"), agent(said)))["open"], want, said)

    def test_promises_of_a_worker_outlive_a_pause_but_not_a_report(self):
        def call(id_, body, **result):
            return [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": id_, "name": "Bash", "input": {
                "command": "orca-ide orchestration send --type worker_done --subject x --body '%s' --outcome succeeded" % body}}]}},
                    {"type": "user", "message": {"content": [dict({"type": "tool_result", "tool_use_id": id_, "content": ""}, **result)]}}]
        def draft(text):
            return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "d", "name": "Write", "input": {"content": text}}]}}
        start = [user(PREAMBLE + "Один"), agent("Беру в работу: все четыре шаблона")]
        for rows, want in ((call("1", "Готово"), []), (call("1", "Готово", is_error=True), ["все четыре шаблона"]), (call("1", "Пауза, задание не закончено"), ["все четыре шаблона"]),
                           (call("1", "Не сделано из взятого: три шаблона"), ["Не сделано: три шаблона"]), (call("1", "Не сделано из взятого: ничего. Готово"), []),
                           (call("1", "Не сделано из взятого:\n\n| Что | Почему |\n|---|---|\n| три шаблона | нет образцов |"), ["Не сделано: три шаблона — нет образцов"]),
                           (call("0", "Не сделано из взятого: три шаблона", is_error=True) + call("1", "Сделано всё. Проверено."), []),
                           ([draft("Не сделано из взятого: три шаблона")] + call("1", "Сделано всё. Проверено."), [])):
            w = words.read(self.log(*start, *rows, user(PREAMBLE + "Два")))
            self.assertEqual((w["open"], w["promised"]), (want, []))

    def test_many_promises_keep_the_first_and_the_last(self):
        lines = ["обещание %d %s" % (n, "слово " * 30) for n in range(60)]
        kept = words.kept(lines)
        self.assertLess(sum(map(len, kept)), 2500)
        self.assertEqual((kept[0], kept[-1]), (lines[0], lines[-1]))
        self.assertTrue(any("more in the log" in x for x in kept))

    def test_the_switches(self):
        self.log(user("Делай все"), agent("Беру в работу: все четыре."))
        self.assertIn("«Беру в работу:", self.charter("startup"))
        off = self.charter(V1RUS_PROMISE="0")
        self.put(".claude/acceptance.config.json", '{"promise": false}')
        for text in (off, self.charter()):
            self.assertNotIn("Беру в работу", text)
            self.assertNotIn("Делай все", text)
            self.assertIn("## Hard rules", text)
            self.assertNotIn("<!--", text)
        self.assertNotIn("promise", self.brief())

    def test_a_mission_session_starts_with_them(self):
        d = self.root / "task"
        d.mkdir()
        (d / "request.md").write_text("Делай все", encoding="utf-8")
        (d / "STATE.md").write_text("- Status: in progress\n- Promise: все четыре, начинаю с первой\n", encoding="utf-8")

        def start(source, **env):
            return subprocess.run([sys.executable, str(CORE / "hooks/mission-hooks.py")], capture_output=True, text=True, input=json.dumps(
                {"hook_event_name": "SessionStart", "source": source, "cwd": str(self.proj)}), env=dict(
                    self.env, V1RUS_MISSION="m", V1RUS_MISSION_DIR=str(d), V1RUS_MISSION_STEP="M1.S1", V1RUS_MISSION_SESSION="1", **env)).stdout
        for source in ("startup", "compact"):
            text = json.loads(start(source))["hookSpecificOutput"]["additionalContext"]
            self.assertIn("все четыре, начинаю с первой", text)
            self.assertIn("Делай все", text)
        self.assertEqual(start("startup", V1RUS_PROMISE="0"), "")

    def test_the_report_starts_with_what_is_left(self):
        self.start(command(), language="ru")
        state = self.task / "STATE.md"
        state.write_text((state.read_text(encoding="utf-8") if state.exists() else "") + "- Promise: все четыре программы, начинаю с первой\n", encoding="utf-8")
        self.work()
        self.accept("run", code=0)
        self.search()
        self.assertEqual(json.loads(self.accept("brief", "full", code=0).stdout)["promise"], "все четыре программы, начинаю с первой")
        data = {"criteria": [{"id": "AC-1", "verdict": "confirmed", "evidence": "`./app.sh` printed fine"}], "nearby": [], "test_changes": [], "headline": "Первая программа читается", "summary": ["Работает."]}
        r = self.accept("record", "full", data=data, code=4)
        self.assertIn("left is a list", r.stdout + r.stderr)
        self.accept("record", "full", data=dict(data, left=["Обещали четыре программы, три не начаты"]), code=4)
        self.accept("record", "full", data=dict(data, left=[{"what": "Три программы из четырёх", "why": "нет доступа | ключа"}]), code=0)
        self.accept("report", code=0)
        top = self.report().split("\n")[:9]
        self.assertEqual(top[2:9], ["**Не сделано из взятого:**", "", "| Что | Почему |", "|---|---|", "| Три программы из четырёх | нет доступа \\| ключа |", "", "Беру в работу: все четыре программы, начинаю с первой"])
        html = (self.home / "REPORT.html").read_text(encoding="utf-8")
        self.assertLess(html.index("<td>Три программы из четырёх</td>"), html.index("Работает."))
        self.assertNotIn("Сделано всё.", self.report() + html)
        records = self.home / "reviews/full.json"          # written by an older version: sentences without a reason
        old = json.loads(records.read_text(encoding="utf-8"))
        old[-1]["left"] = ["Три программы не начаты"]
        records.write_text(json.dumps(old), encoding="utf-8")
        self.accept("report", code=0)
        self.assertIn("| Три программы не начаты | — |", self.report())
        self.accept("record", "full", data=dict(data, left=[]), code=0)
        self.accept("report", code=0)
        self.assertEqual(self.report().split("\n")[2:5], ["**Сделано всё.**", "", "Беру в работу: все четыре программы, начинаю с первой"])
        self.assertNotIn("Не сделано из взятого", self.report())
        self.assertIn("<strong>Сделано всё.</strong>", (self.home / "REPORT.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
