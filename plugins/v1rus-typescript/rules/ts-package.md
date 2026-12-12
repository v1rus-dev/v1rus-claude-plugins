---
paths:
  - "package.json"
  - "**/package.json"
  - "pnpm-workspace.yaml"
  - ".npmrc"
  - "**/.npmrc"
---

# package.json and package-manager config

- A new or bumped dependency passes `evaluate-dependency` before this file changes (npm specifics:
  `ts-supply-chain`). Prefer platform built-ins (`fetch`, `node:test`, `util.parseArgs`, `node:crypto`,
  `structuredClone`). Versions come from the registry, never memory; the lockfile changes in the same commit.
- The project's package manager only (lockfile + `packageManager`); never mix managers, never install or update unprompted.
- `"type": "module"` explicit; `private: true` unless published; `engines.node` without EOL lines.
- Libraries: `exports` is the only entry map, `types` first and `default` last in each entry; `files`
  allowlist (check `npm pack --dry-run`); `sideEffects: false` only when true; never publish `.ts` as the
  entry; ESM-only unless consumers need CJS. `repository.url` exact.
- Internal aliases via `"imports": { "#internal/*": … }`, not tsconfig `paths` alone.
- Dependency lifecycle scripts: default-deny, allowlist by exact package. pnpm settings (`allowBuilds`,
  `strictDepBuilds`, `minimumReleaseAge`, …) live in `pnpm-workspace.yaml`, not `.npmrc`; check the
  names for the project's pnpm version. npm: `ignore-scripts=true` plus explicit `npm rebuild <pkg>`.
- Never switch protections off globally; exceptions name the package and the reason.
- Workspaces: `workspace:*` for internal deps, no cross-package relative imports.
- `overrides` / `resolutions` are a documented exception list, not a way to hide audit findings.
- CI installs frozen (`pnpm install --frozen-lockfile` / `npm ci`); no unpinned `npx` / `dlx` of remote packages.
