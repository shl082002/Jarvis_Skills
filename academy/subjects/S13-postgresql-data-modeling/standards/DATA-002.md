# DATA-002 — Invariants live in DB constraints

> Law card only. Teaching content: `notes/relational-data-discipline.md`

| Field | Value |
|-------|-------|
| **Subject** | S13 |
| **Status** | `approved` |
| **Severity** | `major` |
| **Enforcement** | Architect + Verifier |
| **Notes** | `notes/relational-data-discipline.md` |
| **Version** | 1.0.0 |

## Principle

Invariants that must always hold (uniqueness, required relations, domain checks) are enforced with database constraints where the engine allows.

## Why

App-only checks lose races under concurrency.

## Pass / fail

| Pass | Fail |
|------|------|
| UNIQUE/FK/CHECK for real invariants | Rely on service if-checks alone for uniqueness |

## Exceptions

- Explicit migration / dual-write windows labeled in the change

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Subject notes | internal | `notes/relational-data-discipline.md` |

## Related

- Notes: `notes/relational-data-discipline.md`
