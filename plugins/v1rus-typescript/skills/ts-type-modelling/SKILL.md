---
name: ts-type-modelling
description: |-
  Domain types that make illegal states unrepresentable: discriminated unions, never-guard exhaustiveness, satisfies vs as vs annotation, branded ids, readonly, unions over enums, generics that earn a parameter, Omit/Partial/overload traps. Load when designing state, domain types or public signatures.
---

# Type Modelling

The goal: the wrong program does not compile.

## Illegal states unrepresentable

```ts
// Permits loading + error + data at once; every consumer defends against it.
type State = { loading?: boolean; error?: string; data?: User[] };

type State =
  | { kind: 'idle' }
  | { kind: 'loading' }
  | { kind: 'failed'; error: AppError }
  | { kind: 'loaded'; users: readonly User[] };
```

The discriminant is a literal field with the same name on every member. A function needing exactly
one of `(a?, b?)` takes a union of two argument shapes.

## Exhaustiveness

```ts
const assertNever = (value: never): never => {
  throw new Error(`Unhandled variant: ${JSON.stringify(value)}`);
};
// … default: return assertNever(state);
```

`default: throw new Error('unknown')` compiles forever and guards nothing; the point is the compile
error. The runtime throw still matters for values from outside. Long `if/else if` chains over a union
become a `switch`. Enforced by `switch-exhaustiveness-check` (`ts-lint-and-format`).

## `satisfies`, annotation, `as`

- **Annotation** checks and widens: literals are lost, `routes.typo` becomes a legal read.
- **`as`** asserts and checks nothing meaningful.
- **`satisfies`** checks and keeps the narrow type: config objects, route maps, lookup tables, tokens.

`as` only for a literal you just built or `as const`; never to bridge two shapes (write a mapper).

## Branded identifiers

```ts
declare const brand: unique symbol;
type Brand<T, B extends string> = T & { readonly [brand]: B };
export type UserId = Brand<string, 'UserId'>;
```

Exactly one way produces a branded value: the boundary parse or a validating constructor. A codebase
full of `id as UserId` gets nothing from the brand. Brand confusable ids and unit-bearing primitives
(`Cents`, `Email`), not every string.

## Immutability

`readonly` props and `readonly T[]` for anything the receiver must not change; `as const` freezes the
type, not the object. `readonly` is shallow (`Readonly<T>` recursively where it matters). A function
that mutates its argument says so in its name.

## Unions, not enums

```ts
export const Status = { Draft: 'draft', Sent: 'sent', Paid: 'paid' } as const;
export type Status = (typeof Status)[keyof typeof Status];
```

`enum` emits an untreeshakable object and is nominal (`'draft'` is not assignable to it); `const enum`
breaks under `isolatedModules`.

## Generics

A type parameter that appears once in the signature is an `any` with ceremony. It earns its place by
linking positions (input→output, argument→argument); constrain it and let it be inferred. A readable,
slightly looser type beats a precise one people will `as any` past.

## Utility-type traps

- `Omit<T, K>` does not check `K` against `keyof T`: a typo removes nothing silently.
- `Omit` and `Partial` do not distribute over a union: they collapse it. Map over the union.
- `Partial<T>` as a parameter is usually a missing patch type.
- `interface` declarations merge silently; use `type` unless the contract is meant to be extended.
- Overloads are barely checked against the implementation: prefer a union parameter or a generic.
