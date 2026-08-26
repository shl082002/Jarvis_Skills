# PERF-002 — Bound unbounded lists and queries

> Law card only. Teaching content: `notes/measure-bounds-timeouts.md`

| Field | Value |
|-------|-------|
| **Subject** | S15 |
| **Status** | `approved` |
| **Severity** | `major` |
| **Enforcement** | Builder + Verifier |
| **Notes** | `notes/measure-bounds-timeouts.md` |
| **Version** | 1.0.0 |

## Principle

User-facing and public list/query surfaces enforce pagination or a hard maximum.

## Why

Unbounded reads become outages under growth.

## Pass / fail

| Pass | Fail |
|------|------|
| Page size / LIMIT / cursor present | SELECT * with no bound for a list API |

## Exceptions

- Explicitly measured / principal-approved deviations with a revisit date

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Subject notes | internal | `notes/measure-bounds-timeouts.md` |

## Related

- Notes: `notes/measure-bounds-timeouts.md`
