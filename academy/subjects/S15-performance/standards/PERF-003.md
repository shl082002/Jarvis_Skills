# PERF-003 — Timeouts on external calls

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

Outbound HTTP/DB/RPC calls set an explicit timeout or deadline.

## Why

Hung dependencies cascade into total unavailability.

## Pass / fail

| Pass | Fail |
|------|------|
| Client timeout configured | Await forever on third party |

## Exceptions

- Explicitly measured / principal-approved deviations with a revisit date

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Subject notes | internal | `notes/measure-bounds-timeouts.md` |

## Related

- Notes: `notes/measure-bounds-timeouts.md`
