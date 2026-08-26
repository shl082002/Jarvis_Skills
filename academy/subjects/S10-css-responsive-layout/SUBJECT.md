# S10 — CSS & responsive layout

> Status: **active** · Tier: **B**

## Mission

Own **layout and visual scaling law**: fluid sizing, responsive adaptation,
tokenized rhythm, and when to use viewport vs container queries. Prefer judgment
with exceptions (fixed `px` is valid for borders/hairlines) — never “never use px.”

## In scope

- Relative / fluid sizing (`rem`, `%`, `fr`, `clamp`, container units)
- Viewport media queries for **page** structure; container queries for **components**
- Spacing/type scales as tokens
- Flex/Grid for structure over brittle absolute positioning

## Out of scope

- Brand colors / marketing comps → project design system
- Tailwind vs CSS Modules → conventions
- A11y focus/contrast mechanics beyond zoom-safe type → **S11**

## Employees

| Role | Employee | Enforce |
|------|----------|---------|
| Owner | Designer | visual system |
| Builder | Builder | implementation |
| Enforcer | Verifier | viewport + zoom checks |

## Standards

See [STANDARD-SLOTS.md](./STANDARD-SLOTS.md).
