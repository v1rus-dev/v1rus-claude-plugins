"""What the developer asked, word for word, and how the agent said it understood it. Read from the session's own log, so a compaction loses nothing.

Used by v1rus-look (what the acceptor compares with), hooks/inject-charter.py (the reminder after a compaction), hooks/mission-hooks.py and
v1rus-accept (the `- Understood:` line of a task folder). V1RUS_UNDERSTOOD=0 or `"understood": false` in .claude/acceptance.config.json turns
the line off. Standard library only.

In a dispatched worker the messages are the coordinator's. The developer's words are then only those the assignment quotes: a section
`## Owner's words`, else what stands in quotation marks after "the owner asked". The rest is the coordinator's reading and is never passed off as theirs.
"""

import json
import os
import re

CONFIG = ".claude/acceptance.config.json"
NOTE_RX = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
LINE_RX = re.compile(r"^[\s>*_#-]*(?:Понял[аи]?(?:\s+так)?|Understood)[*_]*\s*:[*_]*\s*(\S.*)$", re.M | re.I)
STATE_RX = re.compile(r"^- Understood:[ \t]*(\S.*)$", re.M)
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
    if os.environ.get("V1RUS_UNDERSTOOD", "1").strip().lower() in ("0", "off", "false", "no"):
        return False
    d = os.path.abspath(project or ".")
    while True:
        try:
            with open(os.path.join(d, CONFIG), encoding="utf-8") as f:
                return json.load(f).get("understood") is not False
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
    """The current assignment of a session: {delegated, at, own, quoted, assignment, understood}. `at` is when it came."""
    out = {"delegated": False, "at": None, "own": [], "quoted": [], "assignment": [], "understood": [], "answers": []}
    try:
        log = open(path or "", "rb")
    except OSError:
        return out
    with log:
        for row in log:
            mine = b'"assistant"' in row and ("Понял".encode() in row or "понял".encode() in row or b"nderstood" in row or b"\\u041f\\u043e\\u043d" in row)
            if not mine and b'"user"' not in row:
                continue
            try:
                e = json.loads(row)
            except ValueError:
                continue
            if not isinstance(e, dict) or any(e.get(k) for k in ("isMeta", "isSidechain", "isCompactSummary")):
                continue
            if e.get("type") == "assistant":
                lines = [m.strip() for m in LINE_RX.findall(text_of(e))]
                out["understood"] += lines
                out["answers"] += [len(out["own"]) - 1] * len(lines)     # which of `own` each line answers
                continue
            text = text_of(e) if e.get("type") == "user" else ""
            if not text or text.startswith(("<", "[Request interrupted")):
                continue
            if DISPATCH_RX.match(text) and TASK_RX.search(text):
                text = text[TASK_RX.search(text).end():].strip()        # a new assignment: what came before belongs to another one
                out.update(delegated=True, at=e.get("timestamp"), own=[], quoted=quoted(text), assignment=[text], understood=[], answers=[])
            elif AGENT_MAIL_RX.match(text):
                out["assignment"].append(text)
                out["quoted"] += quoted(text)
            else:
                out["own"].append(text)
    return out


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
    if w["understood"]:
        out.append("How you said you understood it:\n" + "\n".join("> " + cut(x, 600) for x in w["understood"][-3:]))
    if not out or not (w["delegated"] or w["understood"]):
        return ""
    return "\n".join(["# The request (from the log of this session, not from a summary)"] + out + [
        "The final report starts with what of this is not done."])


def of_task(folder):
    """The `- Understood:` line of a task's STATE.md, or ""."""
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
        out.append("How the request was understood: " + cut(line, 600))
    return "\n".join(out) if line else ""
