---
paths:
  - "**/tests/**/*.rs"
  - "**/benches/**/*.rs"
---

# Rust Test Rules

- Integration tests in `tests/` see only the crate's public API; shared helpers go in `tests/common/mod.rs` (not `tests/common.rs`, which becomes its own test binary).
- Test functions return `Result<(), E>` and use `?` instead of chains of `unwrap()` when setup can fail.
- No real network, clock or global state: inject a trait (`Clock`, repository, HTTP port) and use a handwritten fake. Mocking crates only when the project already uses one.
- Async tests: `#[tokio::test]`; time-dependent logic with `start_paused = true` and `tokio::time::advance`, never real sleeps.
- Tests touching a database or a port isolate their data (a transaction rolled back, a unique schema, or a container per test binary) so they run in parallel.
- Snapshot tests (`insta`): review every `.snap` diff; never accept snapshots blindly.
- Benchmarks are not tests: they are not run by the verification gate unless the task is about performance.
