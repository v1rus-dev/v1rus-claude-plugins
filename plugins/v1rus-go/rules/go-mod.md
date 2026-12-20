---
paths:
  - "go.mod"
  - "go.sum"
  - "go.work"
  - "**/go.mod"
  - "**/go.sum"
  - "**/go.work"
---

# go.mod, go.sum, go.work

- A new or bumped `require`, `tool` or `replace` clears the `evaluate-dependency` gate first. Resolve versions with `go list -m -versions <module>` / `go list -m -u <module>`, never from memory; read the resolved API with `go doc <pkg>@<version>`.
- Change dependencies with `go get <module>@<version>` and `go mod tidy`; never edit `go.sum` by hand. `go mod tidy -diff` previews without writing.
- After a change: `go build ./...`, `go mod verify`, and `govulncheck ./...` (source mode reports reachable calls; say "not installed" if absent). An advisory hit stops the change until the developer decides.
- Do not change the `go` or `toolchain` line as a side effect; the `go` line is the minimum version and sets language semantics.
- No committed local-path `replace`; `go.work` is committed only in a deliberate workspace.
- Dev tools: `go get -tool <module/cmd/x>` and `go tool x` (1.24+); heavy linters are better kept out of the module graph (advisory).
- Check deprecation with `go list -m -json <module>`; vendor only for hermetic or audited builds.
