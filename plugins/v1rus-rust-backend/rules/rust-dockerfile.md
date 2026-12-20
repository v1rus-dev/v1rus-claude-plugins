---
paths:
  - "Dockerfile"
  - "**/Dockerfile"
  - "**/Dockerfile.*"
  - "**/*.Dockerfile"
manifest: Cargo.toml
---

# Dockerfile for a Rust service

- Multi-stage: a builder stage on the official Rust image matching `rust-toolchain.toml`, a runtime
  stage on a slim or distroless base; the runtime image carries only the binary, CA certificates and
  what the binary loads at runtime (migrations if embedded at build time need nothing).
- Cache dependencies before sources: `cargo chef` if the project uses it, else copy manifests and build a
  dummy target first. Build with `--locked --release`; `SQLX_OFFLINE=true` when `.sqlx/` is committed.
- Run as a non-root user; no secrets in `ARG`/`ENV` or layers; config comes from the environment.
- `STOPSIGNAL` and the app's SIGTERM handling agree, so graceful shutdown gets its deadline.
- Pin base images by the tag the project uses (digest if it does); never `latest`.
