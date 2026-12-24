# Adapters: connecting outside tools

v1rus asks for a **capability**, never for a tool by name. An adapter is a small program of your own, in any language, that connects one tool.
It lives outside this plugin. No adapter, a failing one or a slow one never changes a verdict and never stops a task.

| Capability | When | Extra fields it gets | May answer |
|---|---|---|---|
| `tracker` | `event`: `task.started`, `task.finished`, `task.blocked`, `defect.found` | below | `{"id": "...", "url": "..."}`, shown in the report |
| `show` | a task ended (`task.finished`, `task.blocked`) | `path` of `REPORT.html`, `title` | — |
| `capture` | a `screenshot` check, when the project has no `capture` command | `screen`, `state`, `side` (`before`, `after`), `workdir` (a clean copy of that commit), `out` | writes a PNG to `out` |

## Protocol

v1rus runs `<command> <capability>` with one JSON object on stdin and reads one JSON object (or nothing) from stdout. Exit code 0 means done; the last
line of stderr is the reason otherwise. 20 seconds; `capture` has the time of a check. Every object has `protocol` (`v1rus.adapter/v1`), `capability`,
`project`, `slug`, `event`, `key`; ignore fields and events you do not know and exit 0. `event: "ping"` only asks whether you answer.

- `task.started`: `title`, `kind`, `criteria` (`[{"id", "text"}]`), `language`.
- `task.finished`: `title`, `summary`, `verdict` (`PASS`, `PARTIAL`), `count`, `waiting` (`[{"item", "ask"}]`), `branch`, `commit`, `report`, `pictures`.
- `task.blocked`: the same and `question`.
- `defect.found`: `title`, `expected`, `actual`, `steps`, `evidence`, `origin` (`pre-existing`, `neighbour`, `in-scope`), `fingerprint`, `commit`. Only
  problems that stay open: older ones found nearby, accepted risks, what a blocked task leaves broken.

`key` identifies an event. A delivered one is not sent again; one whose answer was lost is, so treat `key` (for a defect `fingerprint`) as "create or
update". Texts are in the task's `language`, with known secrets removed. They describe your product: an adapter that sends them to an outside service
publishes them, so that is your decision, not v1rus's.

## Connecting

Yours, on this machine only: `~/.config/v1rus/adapters.json`. Never write it for the developer without being asked.

```json
{"tracker": {"command": "python3 ~/bin/my-tracker.py", "projects": ["~/code/shop"]}, "show": "my-viewer"}
```

A string serves every project, `projects` limits it. For the whole team: `"adapters": {"tracker": "python3 tools/tracker.py"}` in
`.claude/acceptance.config.json`; it goes first and needs each developer's one-time `v1rus-accept approve <slug>`.
`v1rus-accept adapters --test` says what is connected and whether it answers.

```python
#!/usr/bin/env python3
"""A tracker that is a text file."""
import json, sys
e = json.load(sys.stdin)
if sys.argv[1] == "tracker" and e.get("event") != "ping":
    with open("/tmp/tracker.log", "a", encoding="utf-8") as f:
        f.write("%s %s %s\n" % (e["event"], e["key"], e.get("title", "")))
    print(json.dumps({"id": e["key"]}))
```

A tool that is reachable only through MCP has no adapter: the agent uses it, and pictures it takes are labelled "taken by the agent".
