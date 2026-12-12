---
name: ts-package-structure
description: |-
  Module and package boundaries: exports map as the public API, no deep imports, path aliases via package imports, barrel-file costs, import cycles, sideEffects, workspace package rules. Load when creating a package or module folder, editing exports, adding an alias or index.ts, or fixing a cycle.
---

# Modules and Package Structure

## `exports` is the API

```jsonc
{
  "type": "module",
  "exports": {
    ".":         { "types": "./dist/index.d.ts", "default": "./dist/index.js" },
    "./testing": { "types": "./dist/testing.d.ts", "default": "./dist/testing.js" }
  },
  "sideEffects": false
}
```

- First matching condition wins: `types` first, `default` last; a late `types` makes consumers `any`.
- `main` / `module` / `types` are legacy fallbacks: keep consistent with `exports` or drop them.
- `sideEffects: false` lets bundlers drop modules that register, patch globals or polyfill on import;
  list those files or do not claim it.
- Everything in `exports` is a contract (`v1rus-code-policies`).

## No deep imports

`@acme/billing/dist/internal/format` or `../../other-package/src/x` pins you to the producer's layout.
Enforce with `no-restricted-imports` and the `exports` map; `moduleResolution: "node"` ignores `exports`.

## Aliases

1. Package `imports` subpaths (`"#internal/*": "./src/internal/*.js"`) — honoured by runtime, bundlers and `nodenext`.
2. Bundler alias plus matching tsconfig `paths` — only when a bundler always runs; keep them in sync.
3. tsconfig `paths` alone — only for code that emits nothing.

Few aliases, pointing at package or layer roots, never per file.

## Barrel files

A barrel at a package boundary is the public entry and fine. Inside the package import files
directly: importing through your own barrel creates cycles, invalidates watch builds broadly, weakens
tree-shaking and hides who uses what. No barrels re-exporting barrels.

## Cycles

A cycle typechecks; at runtime one side sees `undefined` bindings at module init, often only in the
production bundle. Extract the shared part or invert a dependency; `import type` cannot create a
runtime cycle. Detect in lint (`import-x/no-cycle`).

## Workspace packages

- Import only what your own `package.json` declares (hoisted phantom deps break under another installer).
- Direction is acyclic: apps depend on shared packages, never the reverse.
- Shared types live in a package imported by name.
- No catch-all `utils` / `common` package; split by capability.

Workspace tooling and task graphs belong to the layer above.
