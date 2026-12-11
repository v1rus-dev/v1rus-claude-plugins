# testbed demo

Fixtures for `tests/test_testbed.py`, the tests of `plugins/v1rus-core/scripts/v1rus-testbed`.

- `service/chat.py` — a small chat service (`http.server` + `sqlite3`, standard library only) with a
  deliberate product bug (`DELETE /messages/<id>` answers 204 and deletes nothing) and endpoints that
  provoke invariants and redaction (`/boom`, `/warn`, `/echo-secret`, `/bytes`, `/flappy`).
- `testbeds/chat/` — the service as a `process` component with two roles (`alice`, `bob`) and
  scenarios: `scenarios/pass/` should pass, `scenarios/neg/` exercise failures, flakiness,
  unverified steps, missing capabilities and invariants (tags `demo-pass` / `demo-neg`).
- `testbeds/chat-never-ready/` — readiness never passes (1 s timeout).
- `testbeds/chat-external/` — the service as an `external` component, URL from `${env:CHAT_URL}`.
- `compose/compose.yml` + `testbeds/chat-compose/` — the same service under docker compose (port published
  on `127.0.0.1` only); its tests are opt-in (`V1RUS_TESTBED_DOCKER_TESTS=1`), the default run uses a fake
  `docker` instead.

The tests copy `service/` and `compose/` to `<tmp>/proj/` and `testbeds/*` to `<tmp>/proj/.claude/testbeds/`
(templates reach the service through `cwd: ../../../service`), put a `python3` that points at the
test interpreter first on `PATH`, and never write to this repository's `.claude/`. Everything runs on
`127.0.0.1`, offline, without Docker (unless the opt-in Docker tests are enabled).

Trust note: templates and scenarios are code. `up` and `run` execute the commands they name with your
rights; read a template like a build script before running it.
