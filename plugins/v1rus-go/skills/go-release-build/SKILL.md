---
name: go-release-build
description: |-
  Go build and release plumbing: Dockerfile, Makefile/Taskfile, ldflags version injection, trimpath, goreleaser, golangci-lint config, CI build steps, PGO. Load when editing those files or setting up reproducible static builds and container images.
---

Read `${CLAUDE_PLUGIN_ROOT}/rules/go-build.md` and [reference/build.md](reference/build.md). Match the repo's existing build tooling. Verify a build change by actually building and inspecting the artifact.
