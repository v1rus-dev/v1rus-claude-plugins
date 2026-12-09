---
name: ts-security-checklist
description: |-
  Use when writing or reviewing TypeScript/JavaScript that touches user input, regular expressions, merging of untrusted objects, child processes, file paths, crypto or secrets; feeds the expert-reviewer security lens.
  Do NOT use for general code review or non-security style issues.
---

# Security checklist (JS/TS)

Apply the `ts-boundaries-validation` skill for untrusted input, then walk `${CLAUDE_PLUGIN_ROOT}/skills/ts-security-checklist/reference/checklist.md`. Report findings with file and line; policy choices (algorithms, key management, auth model) are escalated to the user, not decided. For a deep review hand the diff to `v1rus-core:expert-reviewer` (lens `security`).
