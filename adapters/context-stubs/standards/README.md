# Domain standards (optional)

Project-only engineering law lives **here** after install — never in
`.jarvis/kit/academy/`.

## Rules

1. Use the Academy STANDARD template shape (`academy/templates/STANDARD.template.md`).
2. Prefix IDs with a **project code** so they never collide with kit IDs  
   (`ACME-…`, `PM-…`, `ORBIT-…`).
3. Evidence may cite *this* product’s PRD / ADRs.
4. Register them in a local index if you want (optional `INDEX.md`); the kit
   registry does **not** list domain IDs.

## Layout

```text
WORKROOM/context/standards/
├── README.md                 ← you are here
├── INDEX.md                  ← optional list of domain IDs
└── ACME-EXAMPLE-001.md       ← example shape (delete or replace)
```

## Load order

```text
charter → kit Academy (approved IDs) → context PRODUCT/STACK/CONVENTIONS
        → context/standards/* (domain)
```

Domain standards **add** constraints. They must not silently weaken kit law
(e.g. “swallow errors is fine here”) without Standards Board approval.
