"""Extractors: each one reads one kind of component from a plugin directory.

An extractor is `fn(tree, base, files) -> (value, claimed, problems)`:
    tree     a WorkTree or GitTree
    base     the plugin directory, e.g. "plugins/v1rus-core"
    files    every file under base (repo-relative POSIX paths)
    value    what goes into the plugin's `components[<key>]` (or the plugin itself for "manifest")
    claimed  the files this extractor accounts for
    problems human-readable issues (missing SKILL.md, invalid JSON, ...)

A file no extractor claims is reported as `unclaimed`, so a new kind of component in the
harness cannot slip past the atlas. To teach the atlas a new kind: write one function and add
it to EXTRACTORS.
"""
import hashlib
import json
import posixpath
import re

from . import frontmatter as fmod


def _rel(base, path):
    return path[len(base) + 1:]


def _digest(text):
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()[:10]


def _one_line(s):
    return re.sub(r"\s+", " ", s or "").strip()


_DOC_RE = re.compile(r'^\s*(?:"""|\'\'\')(.*?)(?:"""|\'\'\')', re.S | re.M)


def script_info(path, text):
    """Language, size and the one-line purpose of a script (module docstring or leading comment)."""
    text = text or ""
    lines = text.splitlines()
    first = lines[0] if lines else ""
    if path.endswith(".py") or "python" in first:
        lang = "python"
    elif path.endswith((".js", ".mjs")) or "node" in first:
        lang = "javascript"
    elif path.endswith(".sh") or first.startswith("#!/bin/sh") or "bash" in first:
        lang = "shell"
    else:
        lang = "other"
    summary = ""
    m = _DOC_RE.search(text) if lang == "python" else None
    if m:
        summary = m.group(1).strip().splitlines()[0] if m.group(1).strip() else ""
    else:
        for line in lines[1 if first.startswith("#!") else 0:]:
            s = line.strip()
            if not s:
                if summary:
                    break
                continue
            if s.startswith(("#", "//")):
                s = s.lstrip("#/").strip()
                if s:
                    summary = s
                    break
            else:
                break
    return {"lang": lang, "lines": len(lines), "summary": _one_line(summary), "digest": _digest(text)}


def manifest(tree, base, files):
    path = base + "/.claude-plugin/plugin.json"
    text = tree.read(path)
    if text is None:
        return {}, [], ["%s: missing" % path]
    try:
        data = json.loads(text)
    except ValueError as e:
        return {}, [path], ["%s: invalid JSON (%s)" % (path, e)]
    deps = []
    for d in data.get("dependencies") or []:
        name = d if isinstance(d, str) else (d or {}).get("name")
        if name:
            deps.append(name)
    return {
        "name": data.get("name") or posixpath.basename(base),
        "version": data.get("version") or "",
        "description": _one_line(data.get("description")),
        "dependencies": deps,
    }, [path], []


def skills(tree, base, files):
    out, claimed, problems = [], [], []
    dirs = sorted({_rel(base, f).split("/")[1] for f in files
                   if _rel(base, f).startswith("skills/") and _rel(base, f).count("/") >= 2})
    for d in dirs:
        prefix = "%s/skills/%s/" % (base, d)
        own = [f for f in files if f.startswith(prefix)]
        claimed += own
        text = tree.read(prefix + "SKILL.md")
        if text is None:
            problems.append("%sSKILL.md: missing (the directory is not loaded as a skill)" % prefix)
            continue
        fm = fmod.parse(text)
        out.append({
            "id": d,
            "name": fm.get("name") or d,
            "description": _one_line(fm.get("description")),
            "files": [f[len(prefix):] for f in own if f != prefix + "SKILL.md"],
            # every file of the skill, so an edited reference counts as a modified skill
            "digest": _digest("".join("%s\0%s\0" % (f, tree.read(f) or "") for f in own)),
        })
    return out, claimed, problems


def _md_items(tree, base, files, sub):
    prefix = "%s/%s/" % (base, sub)
    return [f for f in files if f.startswith(prefix) and f.endswith(".md") and f.count("/") == prefix.count("/")]


def agents(tree, base, files):
    out, claimed = [], []
    for f in _md_items(tree, base, files, "agents"):
        text = tree.read(f) or ""
        fm = fmod.parse(text)
        stem = posixpath.basename(f)[:-3]
        item = {
            "id": stem,
            "name": fm.get("name") or stem,
            "description": _one_line(fm.get("description")),
            "skills": fmod.as_list(fm.get("skills")),
            "digest": _digest(text),
        }
        if "tools" in fm:  # absent = inherits every tool; [] would read as "no tools"
            item["tools"] = fmod.as_list(fm.get("tools"))
        for opt in ("model", "effort", "memory", "color"):
            if fm.get(opt):
                item[opt] = fm[opt]
        out.append(item)
        claimed.append(f)
    return out, claimed, []


def commands(tree, base, files):
    out, claimed = [], []
    for f in _md_items(tree, base, files, "commands"):
        text = tree.read(f) or ""
        fm = fmod.parse(text)
        stem = posixpath.basename(f)[:-3]
        item = {"id": stem, "name": stem, "description": _one_line(fm.get("description")),
                "digest": _digest(text)}
        hint = fmod.raw_value(text, "argument-hint")
        if hint:
            item["argumentHint"] = hint.strip("\"'") if hint[:1] in "\"'" else hint
        out.append(item)
        claimed.append(f)
    return out, claimed, []


def rules(tree, base, files):
    out, claimed, problems = [], [], []
    for f in _md_items(tree, base, files, "rules"):
        if posixpath.basename(f) == "README.md":
            continue  # claimed by docs
        text = tree.read(f) or ""
        stem = posixpath.basename(f)[:-3]
        paths = fmod.rule_paths(text)
        if not paths:
            problems.append("%s: no `paths:` list path-rules.py can read, so the rule never fires" % f)
        out.append({
            "id": stem,
            "title": fmod.first_heading(text),
            "paths": paths,
            "digest": _digest(text),
        })
        claimed.append(f)
    return out, claimed, problems


_SCRIPT_RE = re.compile(r"hooks/([\w.-]+)")


def hooks(tree, base, files):
    """Hook wiring from hooks/hooks.json plus the hook scripts it (or nothing) runs."""
    path = base + "/hooks/hooks.json"
    claimed, problems, wiring = [], [], []
    text = tree.read(path)
    if text is not None:
        claimed.append(path)
        try:
            data = json.loads(text)
        except ValueError as e:
            data = {}
            problems.append("%s: invalid JSON (%s)" % (path, e))
        for event, groups in sorted((data.get("hooks") or {}).items()):
            for g in groups or []:
                for h in g.get("hooks") or []:
                    cmd = h.get("command") or ""
                    m = _SCRIPT_RE.search(cmd)
                    entry = {"event": event, "matcher": g.get("matcher") or "",
                             "script": m.group(1) if m else cmd, "type": h.get("type") or "command"}
                    if h.get("timeout") is not None:
                        entry["timeout"] = h["timeout"]
                    wiring.append(entry)
    scripts = [f for f in files if f.startswith(base + "/hooks/") and f != path
               and not f.endswith(".md") and f.count("/") == base.count("/") + 2]
    claimed += scripts
    used = {w["script"] for w in wiring}
    names = {posixpath.basename(s) for s in scripts}
    for w in wiring:
        if w["script"] not in names and "/" not in w["script"] and "." in w["script"]:
            problems.append("%s: %s runs hooks/%s, which does not exist" % (path, w["event"], w["script"]))
    out = []
    for s in scripts:
        item = {"name": posixpath.basename(s), "wired": posixpath.basename(s) in used}
        item.update(script_info(s, tree.read(s)))
        item["events"] = sorted({w["event"] for w in wiring if w["script"] == item["name"]})
        out.append(item)
    return {"wiring": wiring, "scripts": out}, claimed, problems


def charter(tree, base, files):
    for path in (base + "/hooks/charter.md", base + "/charter.md"):
        if path in files:
            text = tree.read(path) or ""
            return {"path": _rel(base, path), "chars": len(text),
                    "sections": [l[3:].strip() for l in text.splitlines() if l.startswith("## ")],
                    "digest": _digest(text)}, [path], []
    return None, [], []


def docs(tree, base, files):
    keep = [f for f in files if _rel(base, f) == "README.md"
            or _rel(base, f).startswith("references/")
            or _rel(base, f) == "rules/README.md"]
    return [_rel(base, f) for f in keep], keep, []


def scripts(tree, base, files):
    """Executables a plugin ships outside hooks/ (e.g. a runner), with who mentions them."""
    keep = [f for f in files if _rel(base, f).startswith("scripts/")]
    texts = {f: tree.read(f) or "" for f in files
             if f.endswith(".md") and not _rel(base, f).startswith(("references/", "scripts/"))}
    out = []
    for f in keep:
        name = posixpath.basename(f)
        item = {"path": _rel(base, f), "name": name}
        item.update(script_info(f, tree.read(f)))
        item["referencedBy"] = sorted(_rel(base, g) for g, t in texts.items() if name in t)
        out.append(item)
    return out, keep, []


# key -> extractor. "manifest" fills the plugin's own fields; the rest go under components.
EXTRACTORS = [
    ("manifest", manifest),
    ("skills", skills),
    ("agents", agents),
    ("commands", commands),
    ("rules", rules),
    ("hooks", hooks),
    ("charter", charter),
    ("docs", docs),
    ("scripts", scripts),
]
