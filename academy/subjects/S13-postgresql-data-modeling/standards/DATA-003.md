# DATA-003 — Multi-row invariants use transactions

> Law card only. Teaching content: `notes/relational-data-discipline.md`

| Field | Value |
|-------|-------|
| **Subject** | S13 |
| **Status** | `approved` |
| **Severity** | `blocker` |
| **Enforcement** | Architect + Verifier |
| **Notes** | `notes/relational-data-discipline.md` |
| **Version** | 1.0.0 |

## Principle

Writes that must succeed or fail together run in an explicit transaction.

## Why

Partial commits create corrupt intermediate states.

## Pass / fail

| Pass | Fail |
|------|------|
| BEGIN…COMMIT around multi-statement invariant | Auto-commit half-updates |

## Exceptions

- Explicit migration / dual-write windows labeled in the change

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Subject notes | internal | `notes/relational-data-discipline.md` |

## Related

- Notes: `notes/relational-data-discipline.md`
