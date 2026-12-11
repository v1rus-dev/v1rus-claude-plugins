#!/usr/bin/env python3
"""Generate the atlas data model (stdlib only, Python 3.9+).

Usage:
  generate.py snapshot [--ref REF] [--out FILE]   one snapshot: the working tree, or commit REF
  generate.py history  [--ref REF] [--all-parents] [--out FILE]
                                                   one snapshot per distinct state on REF's history
  generate.py check                                working tree: exit 1 if a plugin file is not
                                                   understood by any extractor, or on a problem
Default output: atlas/data/<snapshot|history>.json (git-ignored; rebuild instead of committing).
"""
import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from atlasgen.history import build_history, commits  # noqa: E402
from atlasgen.model import build_snapshot  # noqa: E402
from atlasgen.tree import GitTree, WorkTree  # noqa: E402


def load_meta():
    return json.loads((HERE / "meta.json").read_text(encoding="utf-8"))


def write(data, out):
    out = pathlib.Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wrote %s (%d KB)" % (out, out.stat().st_size // 1024))


def unclaimed(snap):
    return ["%s/%s" % (p["dir"], f) for p in snap["plugins"].values() for f in p["unclaimed"]]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("--ref")
    s.add_argument("--out", default=str(HERE / "data/snapshot.json"))
    h = sub.add_parser("history")
    h.add_argument("--ref", default="HEAD")
    h.add_argument("--all-parents", action="store_true", help="follow merged branches too")
    h.add_argument("--out", default=str(HERE / "data/history.json"))
    sub.add_parser("check")
    a = ap.parse_args(argv)
    meta = load_meta()

    if a.cmd == "snapshot":
        if a.ref:
            info = commits(ROOT, a.ref, first_parent=True)[-1]
            with GitTree(ROOT, info["commit"]) as tree:
                snap = build_snapshot(tree, meta, ref=info)
        else:
            snap = build_snapshot(WorkTree(ROOT), meta)
        write(snap, a.out)
        return 0

    if a.cmd == "history":
        hist = build_history(ROOT, meta, a.ref, first_parent=not a.all_parents)
        write(hist, a.out)
        print("%d commits, %d distinct states" % (len(hist["timeline"]), len(hist["snapshots"])))
        return 0

    snap = build_snapshot(WorkTree(ROOT), meta)
    bad = unclaimed(snap)
    for f in bad:
        print("atlas: no extractor understands %s (teach atlas/atlasgen/extract.py)" % f)
    for p in snap["problems"]:
        print("atlas: %s" % p)
    st = snap["stats"]
    print("atlas: %d plugins, %d skills, %d agents, %d commands, %d rules, %d hook scripts"
          % (st["plugins"], st["skills"], st["agents"], st["commands"], st["rules"], st["hookScripts"]))
    return 1 if bad or snap["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
