---
name: ts-lint-and-format
description: |-
  The lint gate: ESLint flat config, type-aware typescript-eslint via projectService, rules that need type info, v1rus additions, Prettier owning formatting, disable-comment discipline, zero warnings in CI. Load when editing eslint.config, adding or disabling a rule, or wiring lint scripts.
---

# Lint and Format

## Flat config

`eslint.config.js` exports an array; `.eslintrc` and its `extends` cascade are legacy. Shared configs
are spread in order (later wins); `files` / `ignores` are per entry, and an entry with only `ignores`
replaces `.eslintignore`; plugins are imported values; `reportUnusedDisableDirectives` lives in `linterOptions`.

```js
export default [
  { ignores: ['dist/**', 'coverage/**'] },
  ...tseslint.configs.strictTypeChecked,
  ...tseslint.configs.stylisticTypeChecked,
  {
    languageOptions: { parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname } },
    linterOptions: { reportUnusedDisableDirectives: 'error' },
    rules: { /* v1rus additions */ },
  },
  eslintConfigPrettier,
];
```

## Type-aware rules

Without `projectService` (or `project`) these are silently absent: `no-floating-promises`,
`no-misused-promises`, `await-thenable`, the `no-unsafe-*` family (stops `any` spreading),
`switch-exhaustiveness-check`, `no-unnecessary-condition`, `consistent-type-imports`, `require-await`.
Slower is not a reason to drop them: lint sources only and cache in CI.

## v1rus additions

- `@typescript-eslint/no-explicit-any` and `no-non-null-assertion`: `error`.
- `@typescript-eslint/no-unused-vars`: `error`, `argsIgnorePattern` / `varsIgnorePattern` `'^_'`.
- `no-restricted-imports` (or `import-x/no-restricted-paths`) for deep and cross-layer imports.
- `import-x/no-cycle`; `eqeqeq` with `smart`.

Framework rule sets (React, a11y, Node/Nest) are added by the layers above.

## Formatting

Prettier formats, ESLint checks correctness: `eslint-config-prettier` last, no stylistic ESLint rules,
no Prettier-through-ESLint; `prettier --check` in CI.

## Escapes

One rule, one line, a reason after `--` saying why the rule is wrong here:
`// eslint-disable-next-line <rule> -- <reason>`, `// @ts-expect-error -- <reason>`. Never `@ts-ignore`
or a file-level disable.

## The gate

`eslint . --max-warnings=0` and a separate `tsc --noEmit`, both over the whole repo in CI. A rule is
`error` or removed. New lint plugins or shared configs pass `evaluate-dependency`.
