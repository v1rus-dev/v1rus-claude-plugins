---
name: ts-security-checklist
description: |-
  JS/TS-specific security checklist: injection sinks, prototype pollution, ReDoS, child processes, paths, crypto, secrets. Load when JS/TS code touches untrusted input or these APIs; the general security review is expert-reviewer's security lens.
---

# Security checklist (JS/TS)

This is the language-specific list; the review itself (threat model, auth, policy) is
`v1rus-core:expert-reviewer` with lens `security`, which can be handed this checklist.

1. Untrusted input is parsed at the boundary (`ts-boundaries-validation`).
2. Walk [reference/checklist.md](reference/checklist.md); report findings with file and line.
3. Policy choices (algorithms, key management, auth model) go to the developer, not decided here.
