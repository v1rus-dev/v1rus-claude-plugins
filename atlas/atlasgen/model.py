"""Build one snapshot of the harness (schema below) from a tree.

Snapshot, schema 1:
{
  "schema": 1,
  "ref": {"commit", "date", "subject"} | {"worktree": true},
  "marketplace": {"name", "description"},
  "layers": [{"depth", "id", "title", "description", "plugins": [plugin ids]}],
  "plugins": {
    "<id>": {
      "id", "name", "version", "description", "category", "origin", "listed",
      "dependencies": [ids], "depth",
      "components": {"skills": [...], "agents": [...], "commands": [...], "rules": [...],
                     "hooks": {"wiring": [...], "scripts": [...]}, "charter": {...} | null,
                     "docs": [paths], "scripts": [{"path", "name", "lang", "lines", "summary",
                                                   "referencedBy"}]},
      "unclaimed": [paths]
    }
  },
  "tooling": [{"path", "name", "lang", "lines", "summary", "mentionedBy": [paths]}],
  "stats": {"plugins", "skills", "agents", "commands", "rules", "hookScripts", "pluginScripts",
            "tooling"},
  "problems": [str]
}
Depth = longest dependency path down to a plugin without dependencies (core = 0).
"""
import json
import posixpath

from .extract import EXTRACTORS, script_info

SCHEMA = 1
PLUGINS_DIR = "plugins"
MARKETPLACE = ".claude-plugin/marketplace.json"
# Repository tooling: scripts that maintain, check, package or install the harness.
TOOLING_PREFIXES = ("scripts/", ".githooks/", "atlas/generate.py", "install.sh")
# Files whose text tells who runs a tooling script (git hooks, CI, the docs agents follow).
CALLER_PREFIXES = (".githooks/", ".github/workflows/", ".gitlab-ci.yml", "CLAUDE.md", "README.md",
                   "scripts/", "install.sh")
# Everything a snapshot is built from; history keys its states on these paths.
STATE_PATHS = (PLUGINS_DIR, MARKETPLACE, "scripts", ".githooks", "install.sh", "atlas/generate.py",
               ".github/workflows", ".gitlab-ci.yml", "CLAUDE.md", "README.md")


def _tooling(tree):
    files = tree.files("")
    tools = [f for f in files if f.startswith(TOOLING_PREFIXES) and not f.endswith(".md")]
    callers = {f: tree.read(f) or "" for f in files if f.startswith(CALLER_PREFIXES)}
    out = []
    for f in tools:
        name = posixpath.basename(f)
        item = {"path": f, "name": name}
        item.update(script_info(f, tree.read(f)))
        item["mentionedBy"] = sorted(c for c, t in callers.items() if c != f and name in t)
        out.append(item)
    return out


def _marketplace(tree, problems):
    text = tree.read(MARKETPLACE)
    if text is None:
        problems.append("%s: missing" % MARKETPLACE)
        return {}, []
    try:
        data = json.loads(text)
    except ValueError as e:
        problems.append("%s: invalid JSON (%s)" % (MARKETPLACE, e))
        return {}, []
    entries = []
    for p in data.get("plugins") or []:
        src = (p.get("source") or "") if isinstance(p.get("source"), str) else ""
        entries.append({"name": p.get("name"), "dir": posixpath.normpath(src) if src else None,
                        "category": p.get("category") or ""})
    return {"name": data.get("name") or "", "description": data.get("description") or ""}, entries


def extract_plugin(tree, base):
    """Run every extractor on one plugin directory."""
    files = tree.files(base)
    plugin = {"components": {}}
    claimed, problems = set(), []
    for key, fn in EXTRACTORS:
        value, got, probs = fn(tree, base, files)
        claimed.update(got)
        problems += probs
        if key == "manifest":
            plugin.update(value)
        else:
            plugin["components"][key] = value
    plugin.setdefault("name", posixpath.basename(base))
    plugin["unclaimed"] = [f[len(base) + 1:] for f in files if f not in claimed]
    return plugin, problems


def _depths(plugins, problems):
    depth, visiting = {}, set()

    def visit(pid):
        if pid in depth:
            return depth[pid]
        if pid in visiting:
            problems.append("dependency cycle through %s" % pid)
            return 0
        visiting.add(pid)
        ds = []
        for d in plugins[pid]["dependencies"]:
            if d in plugins:
                ds.append(visit(d) + 1)
            else:
                problems.append("%s depends on unknown plugin %s" % (pid, d))
        visiting.discard(pid)
        depth[pid] = max(ds) if ds else 0
        return depth[pid]

    for pid in plugins:
        visit(pid)
    return depth


def build_snapshot(tree, meta=None, ref=None):
    meta = meta or {}
    problems = []
    market, entries = _marketplace(tree, problems)
    pfiles = tree.files(PLUGINS_DIR)
    dirs = sorted({f.split("/")[1] for f in pfiles if f.count("/") >= 2})
    problems += ["%s: a file directly in %s/ belongs to no plugin" % (f, PLUGINS_DIR)
                 for f in pfiles if f.count("/") == 1]
    listed = {e["dir"]: e for e in entries if e["dir"]}
    plugins = {}
    for d in dirs:
        base = "%s/%s" % (PLUGINS_DIR, d)
        p, probs = extract_plugin(tree, base)
        problems += probs
        entry = listed.get(base)
        p["id"] = p["name"]
        p["dir"] = base
        p["listed"] = entry is not None
        p["category"] = entry["category"] if entry else ""
        p["origin"] = "marketplace"
        p.setdefault("version", "")
        p.setdefault("description", "")
        p.setdefault("dependencies", [])
        if not entry:
            problems.append("%s: not listed in %s" % (base, MARKETPLACE))
        plugins[p["id"]] = p
    for e in entries:
        if e["dir"] and e["dir"] not in {p["dir"] for p in plugins.values()}:
            problems.append("%s lists %s, but %s does not exist" % (MARKETPLACE, e["name"], e["dir"]))

    depth = _depths(plugins, problems)
    for pid, p in plugins.items():
        p["depth"] = depth[pid]

    titles = (meta.get("layers") or {})
    layers = []
    for dpt in sorted(set(depth.values())):
        m = titles.get(str(dpt)) or {}
        layers.append({"depth": dpt, "id": m.get("id") or "layer-%d" % dpt,
                       "title": m.get("title") or "Layer %d" % dpt,
                       "description": m.get("description") or "",
                       "plugins": sorted(pid for pid in plugins if depth[pid] == dpt)})

    def total(key):
        return sum(len(p["components"].get(key) or []) for p in plugins.values())

    stats = {
        "plugins": len(plugins),
        "skills": total("skills"),
        "agents": total("agents"),
        "commands": total("commands"),
        "rules": total("rules"),
        "hookScripts": len({s["name"] for p in plugins.values()
                            for s in (p["components"].get("hooks") or {}).get("scripts", [])}),
        "pluginScripts": sum(len(p["components"].get("scripts") or []) for p in plugins.values()),
    }
    tooling = _tooling(tree)
    stats["tooling"] = len(tooling)
    return {
        "schema": SCHEMA,
        "ref": ref or {"worktree": True},
        "marketplace": market,
        "layers": layers,
        "plugins": plugins,
        "tooling": tooling,
        "stats": stats,
        "problems": problems,
    }
