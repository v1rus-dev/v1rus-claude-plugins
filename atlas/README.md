# Atlas

A visual map of the harness, generated from this repository. This directory holds the data
generator; the views will read only its output, never the repository itself.

```
python3 atlas/generate.py check      # exit 1 if a plugin file is not understood, or on a problem
python3 atlas/generate.py snapshot   # working tree -> atlas/data/snapshot.json   (--ref REF for a commit)
python3 atlas/generate.py history    # every first-parent commit -> atlas/data/history.json (--all-parents)
```

`atlas/data/` is git-ignored: rebuild it instead of committing. Stdlib only, Python 3.9+.

## Model

The schema is documented at the top of `atlasgen/model.py` (snapshot) and `atlasgen/history.py`
(history). In short:

- **snapshot**: marketplace, `layers` (by dependency depth, titles from `meta.json`), `plugins`
  (manifest fields, `depth`, `components`, `unclaimed`), `tooling` (repository scripts), `stats`,
  `problems`.
- **components** per plugin: `skills`, `agents`, `commands`, `rules` (with `paths` globs),
  `hooks` (`wiring` from `hooks.json` and the hook `scripts` with their events), `charter`,
  `docs`, `scripts` (shipped executables, with the files that reference them).
- Every script carries `lang`, `lines` and `summary` (its docstring or leading comment). Every
  item carries a content `digest`, so history can tell "modified" from "unchanged".
- **history**: `snapshots` keyed by the state of `plugins/`, the marketplace file and the
  tooling; a `timeline` of commits pointing at a state, with a `changes` diff where it changed.

## Extending

- **New kind of component** in a plugin: `check` (and `tests/test_atlas.py`) fails with
  "no extractor understands <file>". Write one function in `atlasgen/extract.py` and add it to
  `EXTRACTORS`; nothing else changes.
- **New layer depth**: add its title to `meta.json` (the coverage test asks for it).
- Hand-written data lives only in `meta.json`; everything else is read from the repository.
