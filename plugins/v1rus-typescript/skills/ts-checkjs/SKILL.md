---
name: ts-checkjs
description: |-
  Type safety for a plain JavaScript project without migrating: checkJs, // @ts-check, JSDoc types and generics, when to move a file to .ts. Load when a JS (ESM or CJS) codebase needs type checking; not for TypeScript projects.
---

# Plain JS with checkJs

1. Add a `tsconfig.json` (plain-JS variant of `ts-project-config`) and run `tsc` as the gate.
2. JSDoc style, restrictions of newer compilers, migration criteria: [reference/jsdoc.md](reference/jsdoc.md).
3. `rules/typescript.md` matches only TS files: for `.js` / `.mjs` / `.cjs` load `typescript-conventions`,
   `ts-type-modelling` and `ts-boundaries-validation` explicitly.
