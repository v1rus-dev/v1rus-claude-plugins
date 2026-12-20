---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
  - "**/hooks/**/*.ts"
  - "**/use-*.ts"
---

# React rules

Only what a model omits without a reminder; idiomatic React is left to `eslint-plugin-react(-hooks)`,
TypeScript rules to `v1rus-typescript`. A clearly established project convention wins.

## Render is pure

- No `Date.now()`, `new Date()`, `Math.random()`, `crypto.randomUUID()`, `window`, `localStorage` or
  `navigator` during render: server and client markup diverge (hydration error). Compute in a handler or
  effect, or pass as a prop. Client-only values render the server-safe variant first and upgrade after mount.
- No mutation during render: no setter call, no ref write, no push into a prop.

## State and effects

- Never copy a prop or query result into `useState`; derive during render (`useMemo` only if expensive).
- Reset state on an entity change with `key` (`<Editor key={id} />`), not an effect.
- An effect only synchronises with something outside React (subscription, browser API, imperative
  widget). Not for: derived data (compute), reacting to a user action (handler), fetching (server
  component or query library), notifying a parent (call the callback in the handler).
- Every effect that starts something returns its cleanup (unsubscribe, `clearTimeout`, `abort()`); never
  hide the Strict Mode double-run with a mounted flag.
- Never silence `react-hooks/exhaustive-deps` without a comment why the value cannot change; usually the
  fix is a ref, a functional setter or hoisting the function.

## Hooks, keys, context

- Expensive initial values are lazy: `useState(() => compute())`.
- A ref is not reactive and is not read during render.
- `key` comes from the data (an id), never the index on a list that can reorder/filter/prepend, never `Math.random()`.
- A context value is memoised or split (state vs stable dispatch); context is for DI of stable values,
  not a fast-changing store (`react-state-management`).

## Elements and inputs

- Interactive element = `button`/`a`/`input`/`summary`, never a `div onClick` (`web-ui-conventions`).
- An input stays controlled (`value`) or uncontrolled (`defaultValue`) for life; `value={undefined}` flips it.
- Every input has a `label`; a placeholder is not one.
- `dangerouslySetInnerHTML` only on sanitised input, with a comment naming the trust source.
- Global listeners in an effect with cleanup, never in render.

## Async

- Work started in a component is cancelled on unmount or input change: pass an `AbortSignal`
  (`v1rus-typescript:ts-async`); otherwise the slower stale response wins.
- Only a server component may be `async`; never `await` in a client render.
