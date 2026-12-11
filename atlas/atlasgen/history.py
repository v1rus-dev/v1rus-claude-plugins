"""The harness over time: one snapshot per distinct state of the files a snapshot is built from
(STATE_PATHS: plugins/, the marketplace file, the repository tooling and the files that
mention it).

History, schema 1:
{
  "schema": 1,
  "head": "<commit>",
  "snapshots": {"<state key>": <snapshot without ref>},
  "timeline": [{"commit", "short", "date", "subject", "parents", "state",
                "changes": <diff> | null}]
}
A commit whose state equals its first parent's reuses that snapshot and gets "changes": null.
Diffs are always taken against the first parent (an empty harness for the root commit).

Diff:
{"added": [plugin ids], "removed": [plugin ids],
 "plugins": {"<id>": {"<field>": [old, new], ...,
                      "<component>": {"added", "removed", "modified"}}},
 "tooling": {"added", "removed", "modified"}}      (keys present only when something changed)
Components are compared generically, so a new extractor's output is diffed with no change here.
"""
import json

from .model import STATE_PATHS, SCHEMA, build_snapshot
from .tree import GitTree, git

PLUGIN_FIELDS = ("version", "dependencies", "description", "category", "listed", "depth")


def commits(root, ref="HEAD", first_parent=True):
    args = ["log", "--reverse", "--topo-order", "--format=%H%x1f%P%x1f%cI%x1f%s"]
    if first_parent:
        args.append("--first-parent")
    out = []
    for line in git(root, *(args + [ref])).splitlines():
        if line:
            h, parents, date, subject = line.split("\x1f", 3)
            out.append({"commit": h, "short": h[:7], "parents": parents.split(), "date": date,
                        "subject": subject})
    return out


def state_key(root, commit):
    parts = []
    for path in STATE_PATHS:
        try:
            parts.append(git(root, "rev-parse", "%s:%s" % (commit, path)).strip()[:12])
        except RuntimeError:
            parts.append("-")
    return ".".join(parts)


def _key(item):
    if isinstance(item, str):
        return item
    return item.get("id") or item.get("path") or item.get("name") or json.dumps(item, sort_keys=True)


def _sig(item):
    if isinstance(item, dict) and item.get("digest"):
        return item["digest"]
    return json.dumps(item, sort_keys=True)


def _flatten(components):
    """{"hooks": {"wiring": [...], "scripts": [...]}} -> {"hooks.wiring": [...], "hooks.scripts": [...]}."""
    out = {}
    for k, v in (components or {}).items():
        if isinstance(v, dict) and "digest" not in v:
            for sk, sv in v.items():
                out["%s.%s" % (k, sk)] = sv
        else:
            out[k] = v
    return out


def _keyed(name, value):
    if value is None:
        return {}
    if isinstance(value, list):
        return {_key(i): i for i in value}
    return {name: value}


def _compare(x, y):
    return {"added": sorted(set(y) - set(x)), "removed": sorted(set(x) - set(y)),
            "modified": sorted(k for k in set(x) & set(y) if _sig(x[k]) != _sig(y[k]))}


def diff(old, new):
    """What changed between two snapshots (either may be None for 'empty harness')."""
    op = (old or {}).get("plugins") or {}
    np_ = (new or {}).get("plugins") or {}
    out = {"added": sorted(set(np_) - set(op)), "removed": sorted(set(op) - set(np_)), "plugins": {}}
    for pid in sorted(set(op) | set(np_)):
        a, b = op.get(pid) or {}, np_.get(pid) or {}
        ch = {}
        if a and b:
            for f in PLUGIN_FIELDS:
                if a.get(f) != b.get(f):
                    ch[f] = [a.get(f), b.get(f)]
        ca, cb = _flatten(a.get("components")), _flatten(b.get("components"))
        for kind in sorted(set(ca) | set(cb)):
            c = _compare(_keyed(kind, ca.get(kind)), _keyed(kind, cb.get(kind)))
            if any(c.values()):
                ch[kind] = c
        if ch:
            out["plugins"][pid] = ch
    tool = _compare(_keyed("tooling", (old or {}).get("tooling") or []),
                    _keyed("tooling", (new or {}).get("tooling") or []))
    if any(tool.values()):
        out["tooling"] = tool
    return out


def build_history(root, meta=None, ref="HEAD", first_parent=True):
    snapshots, timeline, state_of = {}, [], {}
    for c in commits(root, ref, first_parent):
        key = state_key(root, c["commit"])
        state_of[c["commit"]] = key
        if key not in snapshots:
            with GitTree(root, c["commit"]) as tree:
                snap = build_snapshot(tree, meta)
            snap.pop("ref", None)
            snapshots[key] = snap
        # `ref` is walked from the root commit, so every parent has been seen already
        parent_key = state_of.get(c["parents"][0]) if c["parents"] else None
        changes = None if key == parent_key else diff(snapshots.get(parent_key), snapshots[key])
        timeline.append(dict(c, state=key, changes=changes))
    return {
        "schema": SCHEMA,
        "head": timeline[-1]["commit"] if timeline else None,
        "snapshots": snapshots,
        "timeline": timeline,
    }
