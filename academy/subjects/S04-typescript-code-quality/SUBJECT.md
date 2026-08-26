# S04 — TypeScript & typed code quality

> Status: **active** · Tier: **A**

## Mission

Own **portable TypeScript discipline**: honest types at boundaries, no silent
`any` culture, exhaustive handling where the type system can help. Compiler
flags and bundler choice are project conventions.

## In scope

- Boundary typing (`unknown` vs `any`)
- Exhaustiveness for unions
- Typed public module/API surfaces in app code

## Out of scope

- `strict` flag matrix → `WORKROOM/context/CONVENTIONS.md`
- React-specific patterns → **S09**
- Runtime validation library choice (zod/io-ts/…) → conventions

## Employees

| Role | Employee | Enforce |
|------|----------|---------|
| Owner | Builder | implementation |
| Enforcer | Verifier | tsc + review |
