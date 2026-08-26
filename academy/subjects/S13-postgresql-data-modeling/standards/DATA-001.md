# DATA-001 — Schema changes are versioned migrations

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

Schema changes ship as versioned migrations (or equivalent declared history) in version control.

## Why

Undocumented schema drift is unreproducible and unreviewable.

## Pass / fail

| Pass | Fail |
|------|------|
| Migration files reviewed with the change | Manual prod ALTER with no history |

## Exceptions

- Explicit migration / dual-write windows labeled in the change

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Subject notes | internal | `notes/relational-data-discipline.md` |

## Related

- Notes: `notes/relational-data-discipline.md`
