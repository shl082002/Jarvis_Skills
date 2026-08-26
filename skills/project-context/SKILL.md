---
name: project-context
description: Capability layer — load Product Truth, stack, conventions, and optional domain standards from the workroom after install. Use when Academy needs project-specific law, when bootstrapping context/, or when domain rules must not live in the portable kit.
---

# Project context — how the kit learns a product

The portable kit carries **no product domain**. After install, each project fills
`WORKROOM/context/` so Jarvis and employees can load **this** product’s truth.

## Resolve context root

1. `WORKROOM/context/` (default after install: `.jarvis/context/`)
2. Path override in `WORKROOM/POLICY.md` (`project_context: …`) if set

If missing: say so. Do **not** invent Product Truth. Do **not** read a random
`docs/PRD.md` into Academy files.

## Layout

```text
WORKROOM/context/
├── README.md           # what this folder is
├── PRODUCT.md          # vision, goals, non-negotiables — or pointer to project PRD
├── STACK.md            # tech choices — or pointer to project stack doc
├── CONVENTIONS.md      # repo preferences (formatter, folders, naming)
└── standards/          # optional domain standards (overlay)
    └── *.md            # same shape as academy/templates/STANDARD.template.md
```

Install seeds stubs only. Humans fill them (or point at existing project docs).

## Load order (when making engineering decisions)

```text
1. Charter + process skills          (how we work)
2. Kit Academy standards             (portable engineering law)
3. WORKROOM/context/*                (this product)
4. context/standards/*               (domain law for this install only)
```

Domain standards **override** nothing in the charter. They **add** product
constraints. If a domain standard conflicts with an approved Academy standard on
a portable topic (e.g. “swallow errors”), escalate to Standards Board — do not
quietly fork the kit.

## When to open

| Trigger | Action |
|---------|--------|
| Boot / first session on a repo | Check context/ exists; if stubs empty, ask principal to fill or point |
| Design / build touching product rules | Read PRODUCT.md (+ STACK/CONVENTIONS as needed) |
| Domain-only law (payments, clinical, trading…) | Read `context/standards/` — never invent kit Academy subjects for one product |
| `academy` command needs domain evidence | Cite context standards separately from kit IDs |

## Writing domain standards

Use `academy/templates/STANDARD.template.md`. Store under `context/standards/`.
IDs must use a **project prefix** (e.g. `ACME-BILL-001`, `PM-LEDGER-001`) so
they never collide with kit IDs (`GIT-001`, `API-002`).

Install seeds `adapters/context-stubs/standards/ACME-EXAMPLE-001.md` as a
shape sample — replace or delete it; it is not company law.

Optional: keep `context/standards/INDEX.md` as a human list of domain IDs.

## Related

- `skills/academy/` — portable law
- `skills/judgment-library/` — physics teach cards
- `skills/atlas/` — code map (structure, not Product Truth)
