# DATA-004 — Indexes match declared access patterns

> Law card only. Teaching content: `notes/relational-data-discipline.md`

| Field | Value |
|-------|-------|
| **Subject** | S13 |
| **Status** | `approved` |
| **Severity** | `minor` |
| **Enforcement** | Architect + Verifier |
| **Notes** | `notes/relational-data-discipline.md` |
| **Version** | 1.0.0 |

## Principle

Indexes exist for known hot access paths; unused speculative indexes are avoided.

## Why

Wrong indexes cost write latency and confuse operators.

## Pass / fail

| Pass | Fail |
|------|------|
| Index justified by a query/path | Spray indexes without access evidence |

## Exceptions

- Explicit migration / dual-write windows labeled in the change

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Subject notes | internal | `notes/relational-data-discipline.md` |

## Related

- Notes: `notes/relational-data-discipline.md`
