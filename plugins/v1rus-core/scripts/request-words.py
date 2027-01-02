"""What the developer asked, word for word, and what the agent promised to do. Read from the session's own log, so a compaction loses nothing.

Used by v1rus-look (what the acceptor compares with), hooks/inject-charter.py (the reminder after a compaction), hooks/mission-hooks.py and
v1rus-accept (the `- Promise:` line of a task folder). V1RUS_PROMISE=0 or `"promise": false` in .claude/acceptance.config.json turns
the line off. Standard library only.

In a dispatched worker the messages are the coordinator's. The developer's words are then only those the assignment quotes: a section
`## Owner's words`, else what stands in quotation marks after "the owner asked". The rest is the coordinator's reading and is never passed off as theirs.
"""

import json
import os
import re

CONFIG = ".claude/acceptance.config.json"
NOTE_RX = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
LINE_RX = re.compile(r"^[\s>*_#-]*(?:Бер(?:у|[её]м)\s+в\s+работу|Taking\s+on)[*_]*\s*:[*_]*\s*(\S.*)$", re.M | re.I)
LEFT = (r"(?:Не\s+сделано\s+из\s+взятого|Not\s+done\s+of\s+what\s+was\s+taken\s+on)[*_]*\s*:[*_]*[ \t]*"
        r"([^\s][^\n]*|(?:\n+[ \t]*(?:[-*•|]|\d+[.)])[^\n]*)+|)")        # the report opens with it: as a table; in older reports on the line or as a list
LEFT_RX, SENT_LEFT_RX = re.compile(r"^[\s>*_#-]*" + LEFT, re.M | re.I), re.compile(LEFT, re.I)      # said in the chat; written into a report by a command
DONE = r"[\s>*_]*(?:Сделано\s+вс[её]|Everything\s+taken\s+on\s+is\s+done)[*_]*\s*(?:[.!]|['\"]|$)"       # "all but one is done" is not it
DONE_RX = re.compile(r"\A\s*(?:#[^\n]*\n)?" + DONE, re.I)                  # only as the opening: further down it may be about a part of the work
SENT_DONE_RX = re.compile(r"(?:\A|--body[ =]+['\"]|<<-?[ \t]*['\"]?\w+['\"]?[^\n]*\n)\s*(?:#[^\n]*\n)?" + DONE, re.I)
NOTHING_RX = re.compile(r"[\s*_«\"'-]*(?:(?:ничего|вс[её]\s+сделано|nothing|everything\s+is\s+done)\b|(?:нет|none)\s*(?:[.,;)»\"']|$))", re.I)
MARKS = [form for text in ("еру в", "ерём в", "ерем в", "зятого", "делано вс", "worker_done", "aking on", "taken on") for form in (text.encode(), json.dumps(text)[1:-1].encode())]
TASK = r"(?:задани|задач|работ[аыуе]\b|task\b|work\b|assignment\b)\w*"
PAUSE_RX = re.compile(r"^\W*(?:(?:пауза|на\s+паузе|приостановлен[аоы]?|заблокирован[аоы]?|не\s+(?:закончено|завершено)|paused|blocked|unfinished|not\s+finished)(?:\s*(?:[:.,;—–]|$)|\s+-)|blocked\s+(?:by|on)\b)"
                      r"|\b" + TASK + r"(?:(?!\b(?:не|ни|нет|ничего|никто|no|not|nothing|none)\b)[^.\n;:]){0,30}\b(?:не\s+(?:закончен|окончен|заверш[её]н|доделан)[аоы]?|приостановлен[аоы]?|заблокирован[аоы]?|(?:is|are)\s+(?:paused|blocked|unfinished)|"
                      r"not\s+(?:finished|complete))\b|\bне\s+(?:закончил|доделал|завершил)[аи]?\s+" + TASK + r"|\b" + TASK + r"(?:\s+\S*\d\S*)?\s+(?:пока\s+|сейчас\s+)?на\s+паузе\b", re.I | re.M)     # an honest "not finished yet", in the opening of a report
OPENING_RX = re.compile(r"--(?:subject|body)[ =]+(?:'([^']{0,200})|\"([^\"]{0,200}))|<<-?[ \t]*['\"]?\w+['\"]?[^\n]*\n(.{0,200})", re.S)
STATE_RX = re.compile(r"^- Promise:[ \t]*(\S.*)$", re.M)
DISPATCH_RX = re.compile(r"\A.{0,300}\bYou are a dispatched worker\b", re.S)       # Orca's preamble; the task follows its last heading
TASK_RX = re.compile(r"^=== TASK ===[ \t]*\n", re.M)
AGENT_MAIL_RX = re.compile(r"\A─+ From: ")                                         # a message of another agent, not of a person
WHO = r"(?:owner|developer|владел\w+|заказчик\w*|разработчик\w*)"
LABEL = r"(?:the\s+)?(?:(?:owner|developer)['’]?s['’]?\s+(?:own\s+)?words|слова\s+" + WHO + r")"
SECTION_RX = re.compile(r"^(#{1,6})[ \t]*" + LABEL + r"[^\n]*\n(.*?)(?=^(?!\1#)#{1,6}[ \t]|\Z)", re.M | re.S | re.I)      # its own subheadings belong to it
INLINE_RX = re.compile(r"^[ \t>*_-]*(?:" + LABEL + r"[^\n:]{0,60}:[*_]*[ \t]*(«[^»\n]*\n[^»]*»|\S[^\n]*|\n\S.*?(?=\n\s*\n|^#|\Z))|" + WHO +
                       r"[*_]*:[*_]*[ \t]*(«[^»\n]*\n[^»]*»|[«\"“][^\n]*))", re.M | re.S | re.I)      # the next line may be the coordinator's
QUOTE_RX = re.compile(r"\b" + WHO + r"\b[^.!?\n«\"“]{0,60}?\b(?:просил\w*|попросил\w*|сказал\w*|ответил\w*|написал\w*|хочет|asked|said|wrote|answered|wants)\b"
                      r"[^.!?\n«\"“]{0,60}(?:«([^»\n]{3,2000})»|\"([^\"\n]{3,2000})\"|“([^”\n]{3,2000})”)", re.I)


def enabled(project):
    """Whether the line is wanted: looked up from the project's folder to the root of its repository."""
    if os.environ.get("V1RUS_PROMISE", "1").strip().lower() in ("0", "off", "false", "no"):
        return False
    d = os.path.abspath(project or ".")
    while True:
        try:
            with open(os.path.join(d, CONFIG), encoding="utf-8") as f:
                return json.load(f).get("promise") is not False
        except (OSError, ValueError, AttributeError):
            pass
        if os.path.exists(os.path.join(d, ".git")) or os.path.dirname(d) == d:
            return True
        d = os.path.dirname(d)


def text_of(entry):
    c = (entry.get("message") or {}).get("content")
    text = c if isinstance(c, str) else "\n".join(b.get("text", "") for b in c or [] if isinstance(b, dict) and b.get("type") == "text")
    return NOTE_RX.sub("", text).strip()


def quoted(text):
    """The developer's words an assignment carries, as it quotes them."""
    found = [m.strip() for _, m in SECTION_RX.findall(text) if m.strip()] or [(a or b).strip() for a, b in INLINE_RX.findall(text)]
    return found or [next(g for g in m if g).strip() for m in QUOTE_RX.findall(text)]


def read(path):
    """The current assignment of a session: {delegated, at, own, quoted, assignment, promised, open}. `at` is when it came. `promised` are the lines of
    this assignment, `open` those of the whole session no report has settled yet, and what the last report named as not done."""
    out = {"delegated": False, "at": None, "own": [], "quoted": [], "assignment": [], "promised": [], "answers": [], "open": []}
    try:
        log = open(path or "", "rb")
    except OSError:
        return out
    sent, left = {}, None                       # reports on their way to a coordinator; "not done" as last written into one
    with log:
        for row in log:
            mine = b'"assistant"' in row and any(m in row for m in MARKS)
            if not mine and b'"user"' not in row:
                continue
            try:
                e = json.loads(row)
            except ValueError:
                continue
            if not isinstance(e, dict) or any(e.get(k) for k in ("isMeta", "isSidechain", "isCompactSummary")):
                continue
            if e.get("type") == "assistant":
                text = text_of(e)
                for m in sorted([*LINE_RX.finditer(text), *LEFT_RX.finditer(text), *DONE_RX.finditer(text)], key=lambda m: m.start()):
                    if m.re is LINE_RX:
                        out["promised"].append(m.group(1).strip())
                        out["answers"].append(len(out["own"]) - 1)       # which of `own` the line answers
                        out["open"] = [x for x in out["open"] if x != out["promised"][-1]] + out["promised"][-1:]
                    else:
                        out["open"] = not_done(m)
                for b in blocks(e, "tool_use"):
                    data = b.get("input") or {}
                    text = str(data.get("command") or data.get("content") or data.get("new_string") or "")
                    left = ([not_done(m) for m in sorted([*SENT_LEFT_RX.finditer(text), *SENT_DONE_RX.finditer(text)], key=lambda m: m.start())] or [left])[-1]
                    if "worker_done" in text and "orchestration send" in text:
                        sent[b.get("id")] = None if PAUSE_RX.search("\n".join("".join(m) for m in OPENING_RX.findall(text))) or "--outcome failed" in text else left or []
                        left = None
                continue
            if e.get("type") == "user" and sent:
                for b in blocks(e, "tool_result"):
                    rest = sent.pop(b.get("tool_use_id"), None)
                    if rest is not None and not b.get("is_error"):       # refused or not sent: nothing is settled
                        out["open"] = rest
            text = text_of(e) if e.get("type") == "user" else ""
            if not text or text.startswith(("<", "[Request interrupted")):
                continue
            if DISPATCH_RX.match(text) and TASK_RX.search(text):
                text = text[TASK_RX.search(text).end():].strip()        # a new assignment: what came before belongs to another one
                out.update(delegated=True, at=e.get("timestamp"), own=[], quoted=quoted(text), assignment=[text], promised=[], answers=[])
            elif AGENT_MAIL_RX.match(text):
                out["assignment"].append(text)
                out["quoted"] += quoted(text)
            else:
                out["own"].append(text)
    return out


def blocks(entry, kind):
    c = (entry.get("message") or {}).get("content")
    return [b for b in c if isinstance(b, dict) and b.get("type") == kind] if isinstance(c, list) else []


def not_done(match):
    """[what a report names as not done], or [] when it says that nothing is left."""
    if match.re in (DONE_RX, SENT_DONE_RX):
        return []
    text = re.split(r"['\"]\s+--\w", match.group(1))[0]
    if text.lstrip().startswith("|"):
        text = "; ".join(rows(text))
    text = " ".join(text.split())
    return [] if not text or NOTHING_RX.match(text) else ["Не сделано: " + text]


def rows(table):
    """The rows of a Markdown table as "what — why", without its head."""
    out = []
    for line in table.split("\n"):
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if all(re.fullmatch(r":?-+:?", c) for c in cells):
            out = []                            # what stood above this line was the head
        elif any(cells):
            out.append(" — ".join(c for c in cells if c))
    return out


def kept(lines, room=2400):
    """The promises that go back into a session: all of them while they fit, else the oldest and the newest ones, and how many are left out."""
    lines = [cut(x, 400) for x in lines]
    if sum(map(len, lines)) <= room:
        return lines
    first, last, room = [], [], room - 60
    for i in range(len(lines)):                 # in turns from both ends: the first promise is the one a long chat forgets
        x = lines[i // 2] if i % 2 == 0 else lines[-1 - i // 2]
        if len(x) > room:
            break
        room -= len(x)
        first.append(x) if i % 2 == 0 else last.insert(0, x)
    return first + ["[... %d more in the log of this session]" % (len(lines) - len(first) - len(last))] + last


def cut(text, limit):
    return text if len(text) <= limit else text[:limit].rstrip() + " [...]"


def reminder(path):
    """What a session must not lose in a compaction, or ""."""
    w = read(path)
    out = []
    count = len(w["own"])
    own = [w["own"][i] for i in sorted({i for i in w["answers"][-3:] + [count - 3, count - 2, count - 1] if i >= 0})]
    said, room = [], 3000                        # a hook's output has a limit, and the charter stands in it too
    for x in w["quoted"][:3] + own:                         # what each line answers, and the newest
        if room > 100:
            said.append(cut(x, min(1500, room)))
            room -= len(said[-1])
    if said:
        out.append("The developer's own words, verbatim:\n" + "\n".join("> " + x.replace("\n", "\n> ") for x in said))
    elif w["delegated"]:
        out.append("The assignment quotes no words of the developer: everything in it is the coordinator's reading.")
    if w["open"]:
        out.append("What you promised and no report has settled yet (a later line may replace an earlier one):\n" + "\n".join("> " + x for x in kept(w["open"])))
    if not out or not (w["delegated"] or w["promised"] or w["open"]):
        return ""
    return "\n".join(["# The request (from the log of this session, not from a summary)"] + out + [
        "The final report opens with «Сделано всё.», or with «Не сделано из взятого:» and a table «Что | Почему» of what is not done."])


def of_task(folder):
    """The `- Promise:` line of a task's STATE.md, or ""."""
    try:
        with open(os.path.join(folder, "STATE.md"), encoding="utf-8") as f:
            m = STATE_RX.search(f.read())
    except OSError:
        return ""
    return m.group(1).strip() if m and not m.group(1).startswith("<") else ""


def of_mission(folder):
    """The same reminder for a session of a mission, which never saw the conversation."""
    line, out = of_task(folder), []
    try:
        with open(os.path.join(folder, "request.md"), encoding="utf-8") as f:
            text = f.read().strip()
    except OSError:
        text = ""
    if text:
        out.append("The developer's own words (request.md):\n> " + cut(text, 1500).replace("\n", "\n> "))
    if line:
        out.append("What was promised: " + cut(line, 600))
    return "\n".join(out) if line else ""
