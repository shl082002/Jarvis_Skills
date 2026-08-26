# DOCK-003 — One primary role per container

> Law card only. Teaching content: `notes/local-stack-hygiene.md`

| Field | Value |
|-------|-------|
| **Subject** | S16 |
| **Status** | `approved` |
| **Severity** | `minor` |
| **Enforcement** | Happy + Verifier |
| **Notes** | `notes/local-stack-hygiene.md` |
| **Version** | 1.0.0 |

## Principle

Each container has one primary process role (app, db, cache…). Kitchen-sink images are avoided.

## Why

Multi-role containers are hard to scale, restart, and reason about.

## Pass / fail

| Pass | Fail |
|------|------|
| Single primary role | App+DB+Redis in one image as the design |

## Exceptions

- Explicitly measured / principal-approved deviations with a revisit date

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Subject notes | internal | `notes/local-stack-hygiene.md` |

## Related

- Notes: `notes/local-stack-hygiene.md`
