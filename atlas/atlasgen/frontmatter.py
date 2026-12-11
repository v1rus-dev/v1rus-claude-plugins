"""Minimal YAML-frontmatter reader for skill, agent, command and rule files (stdlib only).

Covers the subset this marketplace uses: `key: scalar`, quoted scalars, block scalars
(`|`, `|-`, `>`, `>-`), block lists (`- item`), inline lists (`[a, b]`) and one level of
nested mapping. Anything else is kept as raw text rather than failing.
"""
import re

_FM_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)
_KEY_RE = re.compile(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$")


def split(text):
    """Return (frontmatter_text or None, body)."""
    m = _FM_RE.match(text or "")
    if not m:
        return None, text or ""
    return m.group(1), text[m.end():]


def _scalar(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return re.sub(r'\\(["\\])', r"\1", v[1:-1])
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1].replace("''", "'")
    if v.startswith("[") and v.endswith("]"):
        return [_scalar(x) for x in v[1:-1].split(",") if x.strip()]
    return v


def parse(text):
    """Parse a file's frontmatter into a dict; {} when the file has none."""
    fm, _ = split(text)
    if fm is None:
        return {}
    out = {}
    lines = fm.splitlines()
    i = 0
    while i < len(lines):
        m = _KEY_RE.match(lines[i])
        if not m:
            i += 1
            continue
        key, raw = m.group(1), m.group(2).strip()
        block = []
        j = i + 1
        while j < len(lines) and (not lines[j].strip() or lines[j][:1] in (" ", "\t")
                                  or (raw == "" and lines[j].startswith("- "))):
            block.append(lines[j])
            j += 1
        while block and not block[-1].strip():
            block.pop()
        if re.match(r"^[|>][+-]?$", raw):
            texts = [b.strip() for b in block]
            out[key] = ("\n" if raw[0] == "|" else " ").join(texts).strip()
        elif raw == "" and block and all(b.strip().startswith("- ") or not b.strip() for b in block):
            out[key] = [_scalar(b.strip()[2:]) for b in block if b.strip()]
        elif raw == "" and block:
            sub = {}
            for b in block:
                sm = _KEY_RE.match(b.strip())
                if sm:
                    sub[sm.group(1)] = _scalar(sm.group(2))
            out[key] = sub
        else:
            # a plain scalar may continue on indented lines (folded)
            val = " ".join([raw] + [b.strip() for b in block]).strip() if block else raw
            out[key] = _scalar(val)
        i = j
    return out


def raw_value(text, key):
    """The unparsed text after `key:` (for fields such as argument-hint whose brackets are text)."""
    fm, _ = split(text)
    for line in (fm or "").splitlines():
        m = _KEY_RE.match(line)
        if m and m.group(1) == key:
            return m.group(2).strip()
    return ""


def rule_paths(text):
    """`paths:` globs exactly as path-rules.py reads them: a block list (`- glob`, any indent) or
    an inline list (`[a, b]`). A comma string is NOT read by the hook, so it yields []."""
    fm, _ = split(text)
    globs, in_paths = [], False
    for raw in (fm or "").splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if re.match(r"^paths:\s*$", line):
            in_paths = True
            continue
        if in_paths:
            item = re.match(r"^\s*-\s*(.+?)\s*$", line)
            if item:
                globs.append(item.group(1).strip().strip("\"'"))
                continue
            in_paths = False
        inline = re.match(r"^paths:\s*\[(.*)\]\s*$", line)
        if inline:
            globs.extend(g.strip().strip("\"'") for g in inline.group(1).split(",") if g.strip())
    return [g for g in globs if g]


def as_list(value):
    """A list field that may be written as a YAML list or a comma-separated string."""
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    return [x.strip() for x in str(value).split(",") if x.strip()]


def first_heading(text):
    """The first markdown `# ` heading of the body, or ''."""
    _, body = split(text)
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""
