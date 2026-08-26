# Note: TypeScript boundaries & honesty

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S04 — TypeScript |
| **Covers** | TS-001, TS-002, TS-003 |
| **Version** | 0.1.0 |

## What we extracted

**Types are promises.** At trust boundaries (JSON, network, `localStorage`,
poorly typed SDKs), prefer `unknown` and narrow — do not sprinkle `any` to
silence the compiler. `any` turns off the typechecker for a contagion of call sites.

**Exhaustive unions.** When switching on a discriminated union, handle every
variant (or use `never` in the default) so new variants become compile errors.

**Public surfaces are typed.** Exported functions, shared domain types, and
handlers that cross module boundaries should not rely on implicit `any`.

## Mental model

If the compiler cannot see it, production will surprise you. Lies with `any` are
worse than honest `unknown` + narrowing.

## Do

- Parse external input into typed shapes before use
- `switch (tag)` with a `never` check for leftover cases
- Type exports that other packages/modules import

## Don't

- `as any` to “just ship”
- Catch blocks typed as `any` that rethrow unchecked
- Implicit any on public callbacks

## Examples

### Good

```ts
function handle(x: unknown) {
  if (!isMsg(x)) throw new ValidationError("BAD_MSG")
  // x narrowed
}

function assertNever(x: never): never { throw new Error(String(x)) }
```

### Bad

```ts
function handle(x: any) { return x.foo.bar }
```

## Citations (receipts only)

| Ref | Why | URL |
|-----|-----|-----|
| TS Handbook | Official | https://www.typescriptlang.org/docs/handbook/2/narrowing.html |
| unknown vs any | Official | https://www.typescriptlang.org/docs/handbook/2/functions.html#unknown |
