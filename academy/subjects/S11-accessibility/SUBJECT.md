# S11 — Accessibility

> Status: **active** · Tier: **B**

## Mission

Own **portable accessibility law** aligned to WCAG 2.x intent: operable with
keyboard, perceivable focus, semantic controls, and meaning not carried by color
alone. Target **WCAG 2.2 Level AA** as the default bar unless project context
raises it.

## In scope

- Semantic interactive elements
- Keyboard operability of primary flows
- Focus visible + not fully obscured (WCAG 2.4.7, 2.4.11)
- Accessible names for images/controls
- Color not sole channel for meaning
- Prefer WAI-ARIA APG patterns when building custom widgets

## Out of scope

- Legal attestation / VPAT process → project / policy
- Full AAA criteria unless product requires
- Visual brand contrast palette → design system (still must meet contrast)

## Employees

| Role | Employee | Enforce |
|------|----------|---------|
| Owner | Designer | patterns |
| Enforcer | Verifier | axe + keyboard walk |
| Builder | Builder | implementation |

## Standards

See [STANDARD-SLOTS.md](./STANDARD-SLOTS.md).
