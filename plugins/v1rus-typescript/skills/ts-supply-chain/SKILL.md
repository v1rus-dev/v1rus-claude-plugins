---
name: ts-supply-chain
description: |-
  npm/pnpm mechanics: lockfile and audit failures, lifecycle scripts, release-age and build allowlists, workspaces, publishing with provenance, package.json exports/files/engines. Load for package-manager or publishing work; choosing or bumping a library is evaluate-dependency.
---

# Supply chain and packaging

The adopt/bump decision is the core `evaluate-dependency` gate. This skill adds only the npm side:

1. Gate inputs via npm tooling: `npm view <pkg> name version peerDependencies engines`,
   `npm audit` / `pnpm audit`, the package's own types. Check peer ranges against the project's
   `typescript` / `eslint` (a wrong cap blocks installs).
2. Manifest and manager config: `${CLAUDE_PLUGIN_ROOT}/rules/ts-package.md`.
3. Hardening, publishing and CI: [reference/hardening.md](reference/hardening.md).
4. Never install or update unprompted.
