"""REPORT.html and TESTER.html of v1rus-accept, made from its facts. No scripts, no network, no dependencies.

Everything inserted is escaped. Links and pictures come only from paths the script itself created in the report home.
"""

import base64
import html
import os
import re
from urllib.parse import quote

PICTURE = (".png", ".jpg", ".jpeg", ".gif", ".webp")
VIDEO = (".mp4", ".webm", ".mov")
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
VISIBLE_PAIRS = 6
TESTER_LIMIT = 10 * 1024 * 1024
TONE = {"pass": "good", "PASS": "good", "justified": "good", "needs_human": "wait", "unverified": "wait", "PARTIAL": "wait", "risk": "wait",
        "accepted": "wait", "pre_existing": "wait", "not_judged": "wait"}          # everything else is bad

CSS = """
:root{color-scheme:light dark;--bg:#f6f7f9;--card:#fff;--ink:#16181d;--soft:#5b6270;--line:#e3e6eb;--accent:#4f46e5;
--good:#0f7a4b;--good-bg:#e4f5ec;--wait:#8a5a00;--wait-bg:#fff2d6;--bad:#b3261e;--bad-bg:#fdeae8;--code:#f0f2f5}
@media(prefers-color-scheme:dark){:root{--bg:#0f1115;--card:#171a21;--ink:#eceef2;--soft:#9aa2b1;--line:#272c36;--accent:#a5a1ff;
--good:#5fd6a0;--good-bg:#12291f;--wait:#f0c060;--wait-bg:#2c2310;--bad:#ff8e86;--bad-bg:#331815;--code:#1f242d}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
overflow-wrap:anywhere}main{max-width:960px;margin:0 auto;padding:28px 20px 72px}
.over{margin:0 0 8px;color:var(--soft);font-size:13px}h1{margin:0 0 10px;font-size:30px;line-height:1.2;letter-spacing:-.015em;text-wrap:balance}
h2{margin:44px 0 14px;font-size:20px;letter-spacing:-.01em}h3{margin:20px 0 8px;font-size:16px}p{margin:0 0 8px}a{color:var(--accent)}
.lead{color:var(--soft);font-size:17px;max-width:70ch}.verdict{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin:16px 0 0}
.chip{display:inline-block;padding:2px 10px;border-radius:99px;font-size:13px;font-weight:600;line-height:1.5;white-space:nowrap;background:var(--bad-bg);color:var(--bad)}
.chip.good{background:var(--good-bg);color:var(--good)}.chip.wait{background:var(--wait-bg);color:var(--wait)}.verdict .chip{font-size:15px;padding:5px 14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px}.need{margin-top:22px;border-color:var(--wait)}
.need.none{border-color:var(--line)}.need h2{margin:0 0 8px;font-size:17px}.need ol,.need ul{margin:0;padding-left:22px}.need li{margin:6px 0}
.hint{color:var(--soft);font-size:14px;margin:10px 0 0}.rows{padding:0;margin:0;list-style:none}.rows>li{padding:14px 0;border-top:1px solid var(--line)}
.rows>li:first-child{border-top:0;padding-top:0}.rows>li:last-child{padding-bottom:0}.row{display:flex;gap:14px;justify-content:space-between;align-items:flex-start}
.row>div{min-width:0}.card>ul:not(.rows),.card>ol,td>ul{margin:0 0 14px;padding-left:22px}.card>:last-child,td>ul{margin-bottom:0}.id{white-space:nowrap;color:var(--soft);font-size:13px;font-variant-numeric:tabular-nums}.why{color:var(--soft);font-size:14px;margin:4px 0 0}
details{margin-top:8px}summary{cursor:pointer;color:var(--soft);font-size:14px}summary:hover{color:var(--ink)}
code,pre{font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--code);border-radius:6px}code{padding:1px 5px}
pre{padding:12px 14px;margin:8px 0;overflow:auto;white-space:pre-wrap;max-height:320px}
.shot{margin:0 0 26px}.shot>p{font-weight:600}.shot input{position:absolute;opacity:0;pointer-events:none}
.tabs{display:inline-flex;gap:2px;padding:3px;margin:2px 0 10px;border-radius:10px;background:var(--code)}
.tabs label{padding:3px 12px;border-radius:8px;font-size:14px;color:var(--soft);cursor:pointer}
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr));gap:16px}figure{margin:0}
figcaption{margin-bottom:6px;color:var(--soft);font-size:14px}figure a{display:block}
figure img,.over2 img,video{display:block;max-width:100%;max-height:500px;border:1px solid var(--line);border-radius:10px;background:var(--card)}
.over2{display:none;position:relative;width:fit-content;isolation:isolate}.over2 img+img{position:absolute;inset:0;width:100%;height:100%;mix-blend-mode:difference}
.a:checked~.tabs .la,.d:checked~.tabs .ld{background:var(--card);color:var(--ink);box-shadow:0 1px 2px #0002}.d:checked~.pair{display:none}.d:checked~.over2,.d:checked~.diffnote{display:block}
.shot input:focus-visible~.tabs{outline:2px solid var(--accent)}.diffnote{display:none;color:var(--soft);font-size:14px;margin-top:6px}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));gap:14px}.steps{padding-left:22px;margin:0}.steps li{margin:8px 0}
table{width:100%;border-collapse:collapse;font-size:15px}td,th{padding:10px 8px;border-top:1px solid var(--line);text-align:left;vertical-align:top}th{color:var(--soft);font-size:13px}tr:first-child>*{border-top:0}
@media(max-width:560px){main{padding:18px 14px 56px}h1{font-size:24px}.row{flex-direction:column;gap:6px}h2{margin-top:34px}}
@media print{body{background:#fff}.tabs{display:none}details>*{display:block}}
"""

# The script's own reasons, for readers of another language. Whatever is not here stays as it is.
RU = [(re.compile(rx, re.S), text) for rx, text in (
    (r"^exit 0 with the expected output$", "вывод такой, как ожидался"),
    (r"^exit 0, but the expected output did not appear$", "команда прошла, но ожидаемого вывода не было"),
    (r"^exit (\d+)$", r"команда завершилась с ошибкой (код \1)"),
    (r"^(\d+) tests passed$", r"пройдено тестов: \1"),
    (r"^(\d+) of (\d+) tests failed: (.*)$", r"упало тестов: \1 из \2: \3"),
    (r"^(\d+) tests ran, at least (\d+) expected$", r"выполнено тестов: \1, а нужно не меньше \2"),
    (r"^no fresh test report at (.*) \(exit (\d+)\)$", r"нет свежего отчёта тестов \1 (код \2)"),
    (r"^exit (\d+) although no test failed$", r"код \1, хотя ни один тест не упал"),
    (r"^stopped after (\S+) min$", r"остановлено через \1 мин"),
    (r"^nothing is attached$", "ничего не приложено"),
    (r"^not run$", "не запускалось"),
    (r"^never filled in$", "проверка так и не написана"),
    (r"^flaky: it failed on the same code in run (.*)$", "нестабильно: на этом же коде проверка уже падала"),
    (r"^the failure without the fix is not shown yet \(red is pending\)$", "ещё не показано, что без исправления проверка падает"),
    (r"^red proof: (.*)$", r"доказательство падения без исправления: \1"),
    (r"^the screen did not change: default$", "экран не изменился"),
    (r"^the screen did not change: (.*)$", r"экран не изменился: \1"),
    (r"^the acceptor has not confirmed the obstacle: (.*)$", r"приёмщик не подтвердил препятствие: \1"),
    (r"^the developer says it is wrong$", "вы сказали, что это неверно"),
    (r"^test file deleted$", "файл с тестами удалён"),
    (r"^moved out of the tests$", "убран из тестов"),
    (r"^(\d+) new skip marker\(s\)$", r"новых пропусков тестов: \1"),
    (r"^(\d+) assertion\(s\) fewer$", r"проверок в тестах стало меньше на \1"),
    (r"^expected result \(snapshot or fixture\) changed$", "изменён ожидаемый результат (снимок или данные)"),
    (r"^expected result \(snapshot or fixture\) deleted$", "удалён ожидаемый результат (снимок или данные)"),
    (r"^build file changed$", "изменён файл сборки"), (r"^build file added$", "добавлен файл сборки"), (r"^build file deleted$", "удалён файл сборки"),
    (r"^existing test changed$", "изменён существующий тест"),
    (r"^changes how checks are run$", "меняет то, как запускаются проверки"),
    (r"^a complete `run` for this state of the code$", "полный запуск проверок на текущем коде"),
    (r"^the acceptor has not reviewed this version of the contract$", "приёмщик не смотрел эту версию контракта"),
    (r"^the acceptor rejected the contract$", "приёмщик отклонил контракт"),
    (r"^the obvious search for what else could have broken$", "поиск очевидных поломок рядом"),
    (r"^the non-obvious search for what else could have broken$", "поиск неочевидных поломок рядом"),
    (r"^a `run --nearby` of the recorded scenarios$", "запуск найденных сценариев"),
    (r"^the acceptor's judgement$", "оценка приёмщика"),
    (r"^a judgement of the nearby results that came after it$", "оценка приёмщика после запуска сценариев"),
)]


def say(text, language):
    """One of the script's own sentences in the reader's language."""
    if language != "ru" or not text:
        return text
    before = "broken before this change too: "
    if text.startswith(before):
        return "было сломано и до этой работы: " + say(text[len(before):], language)
    return next((rx.sub(ru, text) for rx, ru in RU if rx.search(text)), text)


def e(text):
    return html.escape(str(text if text is not None else ""), quote=True)


def chip(verdict, t):
    return '<span class="chip %s">%s</span>' % (TONE.get(verdict, ""), e(t.get(verdict, verdict)))


def section(title, body, wrap=True):
    return "<section><h2>%s</h2>%s</section>" % (e(title), '<div class="card">%s</div>' % body if wrap else body) if body else ""


def bullets(items, tag="ul", cls=""):
    return "<%s%s>%s</%s>" % (tag, ' class="%s"' % cls if cls else "", "".join("<li>%s</li>" % e(x) for x in items), tag) if items else ""


def page(title, language, body, source):
    csp = "default-src 'none'; img-src %s; media-src %s; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'" % (source, source)
    return ('<!doctype html>\n<html lang="%s"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="%s">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><title>%s</title>'
            "<style>%s</style></head><body><main>%s</main></body></html>\n" % (e(language), csp, e(title), CSS.strip(), body))


def every_picture(f):
    """[(label, title, state or "", {side: file}, taken by the agent)] of all checks, in the order of the criteria."""
    out = []
    for c in f["e"]["criteria"]:
        for r in c["checks"]:
            x = r["check"]
            for p in r.get("pictures", []):
                shots = {k: p[k] for k in ("before", "design", "after") if p.get(k)}
                if shots:
                    out.append((r["label"], x.get("proves") or c["text"], "" if p["state"] == "default" else x.get("labels", {}).get(p["state"], p["state"]), shots, p["by"] == "agent"))
            if x["type"] == "evidence":
                files = [a for a in r["files"] if a["file"].lower().endswith(PICTURE)]
                before = [a for a in files if a.get("side") == "before"]
                after = [a for a in files if a.get("side") != "before"]
                for i in range(max(len(before), len(after))):
                    shots = {k: v[i]["file"] for k, v in (("before", before), ("after", after)) if i < len(v)}
                    out.append((r["label"], (after or before)[min(i, len(after or before) - 1)]["note"] or x["proves"], "", shots, True))
    return out


def figure(side, src, t, alt):
    img = '<img src="%s" alt="%s" loading="lazy">' % (src, e(alt))
    link = src if src.startswith("data:") else None
    return "<figure><figcaption>%s</figcaption>%s</figure>" % (e(t["side_" + side]), img if link else '<a href="%s">%s</a>' % (src, img))


def comparison(n, item, t, src, tabs=True):
    label, title, state, shots, agent = item
    name = "%s%s" % (title, " — " + state if state else "")
    figures = "".join(figure(k, src(v), t, "%s: %s" % (t["side_" + k], name)) for k, v in shots.items())
    head = '<p>%s <span class="id">%s%s</span></p>' % (e(name), e(label), ", " + e(t["taken_by_agent"]) if agent else "")
    other = shots.get("before") or shots.get("design")
    if not (tabs and other and shots.get("after")):
        return '<div class="shot" id="p-%s">%s<div class="pair">%s</div></div>' % (e(label), head, figures)
    return ('<div class="shot" id="p-%s">%s<input class="a" type="radio" name="v%d" id="a%d" checked><input class="d" type="radio" name="v%d" id="d%d">'
            '<div class="tabs"><label class="la" for="a%d">%s</label><label class="ld" for="d%d">%s</label></div>'
            '<div class="pair">%s</div><div class="over2"><img src="%s" alt=""><img src="%s" alt="%s"></div><p class="diffnote">%s</p></div>' % (
                e(label), head, n, n, n, n, n, e(t["side_by_side"]), n, e(t["side_diff"]), figures, src(other), src(shots["after"]), e(t["side_diff"]), e(t["diff_note"])))


def other_evidence(f, t, src):
    """Attached text and video, and what a red proof showed: the change of something without a screen."""
    out = []
    for c in f["e"]["criteria"]:
        for r in c["checks"]:
            for a in r["files"]:
                ext = os.path.splitext(a["file"])[1].lower()
                note = a.get("note") or r["check"].get("proves", "")
                side = t["side_" + a["side"]] + ": " if a.get("side") else ""
                if ext in VIDEO:
                    out.append('<div class="shot"><p>%s</p><video controls preload="metadata" src="%s"></video></div>' % (e(side + note), src(a["file"])))
                elif a["file"] in f["excerpts"]:
                    out.append('<div class="shot"><p>%s <span class="id">%s</span></p><pre>%s</pre></div>' % (
                        e(side + note), e(r["label"]), e("\n".join(f["excerpts"][a["file"]]))))
            if (r.get("red") or {}).get("proved"):
                out.append('<div class="two shot"><div class="card"><p class="id">%s</p><p>%s</p><pre>%s</pre></div><div class="card"><p class="id">%s</p><p>%s</p></div></div>' % (
                    e(t["was_wrong"]), e(r["check"]["fails_if"]), e(r["check"]["red"].get("match", "")), e(t["now_right"]), e(r["check"]["proves"])))
    return out


def reason(row, t):
    out = []
    if row.get("reason") and (row["verdict"] != "pass" or "answer" in row):
        out.append(e(row["reason"]))
    if "answer" in row:
        out.append(e(t["by_you"]))
    return '<p class="why">%s</p>' % " · ".join(out) if out else ""


def proof(r, t, src):
    """One check of a criterion: what it shows, and the command with its log folded away."""
    x = r["check"]
    text = "<p class='why'>%s %s%s</p>" % (e(r["label"]), e(x.get("proves") or x.get("ask") or x["type"]),
                                         " (%s)" % e(t["red"]) if (r.get("red") or {}).get("proved") else "")
    if r["verdict"] != "pass" or "answer" in r:
        text += reason(r, t)
    if x["type"] == "command":
        log = ' <a href="%s">%s</a>' % (src(r["log"]), e(t["log"])) if r.get("log") else ""
        text += "<details><summary>%s</summary><pre>%s</pre>%s%s</details>" % (e(t["commands"]), e(x["run"]), e(r.get("reason") or ""), log)
    return text


def criteria(f, t, src):
    rows = []
    for c in f["e"]["criteria"]:
        rows.append('<li><div class="row"><div><span class="id">%s</span><div>%s</div>%s%s</div>%s</div></li>' % (
            e(c["id"]), e(c["text"]), '<p class="why">%s</p>' % e(c["reason"]) if c["reason"] else "", "".join(proof(r, t, src) for r in c["checks"]),
            chip(c["verdict"], t)))
    return '<ul class="rows">%s</ul>' % "".join(rows)


def scenarios(f, t, plain=False):
    rows = []
    for n in f["e"]["nearby"]:
        s = n["scenario"]
        link = "" if plain else '<p class="why">%s</p>' % e(s.get("link") or s.get("hypothesis") or "")
        rows.append('<li><div class="row"><div><span class="id">%s</span><div>%s</div>%s%s</div>%s</div></li>' % (
            e(n["id"]), e(s["scenario"]), link, reason(n, t), chip(n["verdict"], t)))
    out = '<ul class="rows">%s</ul>' % "".join(rows) if rows else ""
    if not plain:
        out += "".join('<p class="why">%s</p>' % e(t["none"] % v) for v in f["none"].values() if v)
        if f["left_out"]:
            out += '<p class="why">%s: %s</p>' % (e(t["left_out"]), e("; ".join(f["left_out"])))
    return out


def open_items(f, t, unproved):
    return '<ul class="rows">%s</ul>' % "".join('<li><div class="row"><div><span class="id">%s</span><div>%s</div></div>%s</div></li>' % (
        e(i), e(why), chip(v, t)) for i, v, why in unproved) if unproved else "<p>%s</p>" % e(t["all_checked"])


def header(f, t, mine=True):
    over = " · ".join(x for x in (f["slug"], f["branch"], f["at"][:10]) if x)
    left = '<div class="card need"><h2>%s</h2>%s</div>' % (e(t["left"]), "<table><tr><th>%s</th><th>%s</th></tr>%s</table>" % (
        e(t["what"]), e(t["why_left"]), "".join("<tr><td>%s</td><td>%s</td></tr>" % (e(a), e(b)) for a, b in f["left"]))) if mine and f["left"] else ""
    if mine and f["all_done"]:
        left = '<p class="lead"><strong>%s</strong></p>' % e(t["all_done"])
    line = '<p class="hint">%s: %s</p>' % (e(t["promise"]), e(f["promise"])) if mine and f["promise"] else ""
    return '<p class="over">%s</p><h1>%s</h1>%s%s%s' % (e(over), e(f["headline"]), left, line, "".join('<p class="lead">%s</p>' % e(s) for s in f["summary"]))


def folded(title, body):
    return '<details class="card"><summary>%s</summary>%s</details>' % (e(title), body) if body else ""


def details(f, t):
    """What only a curious reader needs."""
    ev = f["e"]
    tests = "".join("<li><code>%s</code> — %s: %s%s</li>" % (e(c["path"]), e(c["what"]), e(t[c["verdict"]]), " — " + e(c["reason"]) if c.get("reason") else "")
                    for c in ev["test_changes"])
    short = lambda checks: "; ".join(x.get("run") or x.get("ask") or x.get("proves") or x["type"] for x in checks or []) or "—"
    amended = "".join("<li><b>%s</b>, v%s — %s<br>%s: <code>%s</code><br>%s: <code>%s</code></li>" % (
        e(a["criterion"]), e(a["version"]), e(a["reason"]), e(t["was"]), e(short(a["was"])), e(t["now"]), e(short(a["now"]))) for a in f["amended"])
    process = "<p>%s %s</p>%s<p>%s <code>%s</code>, %s <code>%s</code>. %s</p>" % (
        e(f["cost"]), e(t["log_note"]), "<p>%s</p>" % e(t["late"] % f["late"]) if f["late"] else "", e(t["commit"]), e(f["commit"][:10]), e(t["base"]),
        e(ev["base"][:10]), e(ev["base_note"] or ""))
    return "".join((folded(t["decisions"], bullets(f["decisions"])), folded(t["how"], bullets(f["author"].get("how", []) + f["author"].get("technical", []))),
                    folded(t["tests"], "<ul>%s</ul>" % tests if tests else ""), folded(t["amend"], "<ul>%s</ul>" % amended if amended else ""),
                    folded(t["process"], process)))


def report(f, unproved, what_to_do):
    """The page for the developer. Links are relative to the report home, where it lives."""
    t, ev = f["t"], f["e"]
    src = lambda name: quote(name)
    if f["blocked"]:
        return page(f["headline"], f["language"], header(f, t) + stopped(f, t), "'self' file:")
    waiting = [(i, r) for i, r in ev["waiting"] if r["verdict"] in ("needs_human", "unverified")]
    risks = [(i, r) for i, r in ev["waiting"] if r["verdict"] == "risk"]
    out = [header(f, t), '<div class="verdict">%s<span>%s</span></div>' % (chip(f["verdict"], t), e(f["count"]))]
    if ev["missing"]:
        out.append('<div class="card need"><h2>%s</h2>%s</div>' % (e(t["missing"]), bullets(ev["missing"])))
    seen = {p[0] for p in every_picture(f)}
    need = "".join('<li>%s <span class="id">%s</span></li>' % (e(what_to_do(i, r, t)), '<a href="#p-%s">%s</a>' % (e(i), e(i)) if i in seen else e(i))
                   for i, r in waiting)
    out.append('<div class="card need%s"><h2>%s</h2>%s</div>' % ("" if need else " none", e(t["need"]), "<ol>%s</ol><p class='hint'>%s</p>" % (
        need, e(t["answer"])) if need else "<p>%s</p>" % e(t["nothing"])))
    if risks:
        out.append(section(t["risks"], bullets(["%s — %s" % (i, what_to_do(i, r, t)) for i, r in risks])))
    pictures = [comparison(n, p, t, src) for n, p in enumerate(every_picture(f))]
    changed = bullets(f["differences"]) + "".join(pictures[:VISIBLE_PAIRS]) + "".join(other_evidence(f, t, src))
    if pictures[VISIBLE_PAIRS:]:
        changed += "<details><summary>%s (%d)</summary>%s</details>" % (e(t["more"]), len(pictures) - VISIBLE_PAIRS, "".join(pictures[VISIBLE_PAIRS:]))
    out.append(section(t["changed"], changed))
    out.append(section(t["try"], bullets(f["try_it"], "ol", "steps")))
    out.append(section(t["proved"], criteria(f, t, src)))
    out.append(section(t["nearby"], scenarios(f, t)))
    out.append(section(t["unproved"], open_items(f, t, unproved)))
    out.append(section(t["tracked"], bullets(["%s — %s" % (a["title"], " ".join(x for x in (a.get("id"), a.get("url")) if x)) for a in f["tracked"]])))
    out.append(section(t["later"], bullets(f["later"])))
    out.append(section(t["details"], details(f, t), wrap=False))
    return page(f["headline"], f["language"], "".join(out), "'self' file:")


def stopped(f, t):
    b, ev = f["blocked"], f["e"]
    out = ['<div class="verdict"><span class="chip">%s</span><span>%s</span></div>' % (e(t["blocked"]), e(f["count"])),
           '<div class="card need"><h2>%s</h2><p>%s</p><p class="hint">%s</p></div>' % (e(t["question"]), e(b["question"] or b["reason"]), e(t["answer"])),
           section(t["why"], "<p>%s</p>" % e(b["reason"])), section(t["tried"], "<p>%s</p>" % e(b["tried"]) if b["tried"] else "")]
    bad = [r for c in ev["criteria"] for r in c["checks"] if r["verdict"] in ("fail", "error")]
    if bad:
        out.append(section(t["last"], "<p>%s — %s</p>" % (e(bad[-1]["label"]), e(bad[-1].get("reason")))))
    out.append(section(t["done_so_far"], criteria(f, t, quote)))
    out.append(section(t["dirty"], bullets(b["dirty"][:20])))
    out.append(section(t["decisions"], bullets(f["decisions"])))
    return "".join(out)


def tester(f, unproved, home):
    """One file to send: pictures inside, nothing about code, decisions or logs."""
    t, x, spent, skipped, shown = f["t"], f["tester"], 0, 0, []
    cache = {}

    def inline(name):
        if name not in cache:
            with open(os.path.join(home, name), "rb") as h:
                cache[name] = "data:%s;base64,%s" % (MIME[os.path.splitext(name)[1].lower()], base64.b64encode(h.read()).decode())
        return cache[name]
    for item in every_picture(f):
        shots = {k: v for k, v in item[3].items() if os.path.isfile(os.path.join(home, v))}
        size = sum(len(inline(v)) for v in shots.values())
        if not shots or spent + size > TESTER_LIMIT:
            skipped += 1
            continue
        spent += size
        shown.append(comparison(len(shown), item[:3] + (shots, False), t, inline, tabs=False))
    facts = [(t["build"], x.get("build")), (t["where"], x.get("where")), (t["data"], x.get("data"))]
    table = "".join("<tr><th>%s</th><td>%s</td></tr>" % (e(k), bullets(v) if isinstance(v, list) else e(v)) for k, v in facts if v)
    steps = "".join("<tr><td>%d</td><td>%s</td><td>%s</td></tr>" % (i + 1, e(s["do"]), e(s["expect"])) for i, s in enumerate(x["steps"]))
    done = '<ul class="rows">%s</ul>' % "".join('<li><div class="row"><div>%s</div>%s</div></li>' % (e(c["text"]), chip(c["verdict"], t)) for c in f["e"]["criteria"])
    out = [header(f, t, mine=False).replace('<p class="over">', '<p class="over">%s · ' % e(t["for_tester"]), 1), section(t["where"], "<table>%s</table>" % table if table else ""),
           section(t["steps"], "<table><tr><th></th><th>%s</th><th>%s</th></tr>%s</table>" % (e(t["do"]), e(t["expect"]), steps)),
           section(t["changed"], "".join(shown) + ('<p class="why">%s</p>' % e(t["too_big"] % skipped) if skipped else "")),
           section(t["checked"], done), section(t["risks_near"], scenarios(f, t, plain=True)),
           section(t["not_checked"], open_items(f, t, unproved))]
    return page(f["headline"], f["language"], "".join(out), "data:")
