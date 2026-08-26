# TEST-001 — Tests assert behavior, not brittle internals

> Law card only. Teaching content: `notes/testing-discipline.md`

| Field | Value |
|-------|-------|
| **Subject** | S06 |
| **Status** | `approved` |
| **Severity** | `major` |
| **Enforcement** | Builder + Verifier |
| **Notes** | `notes/testing-discipline.md` |
| **Version** | 0.5.0 |

## Principle

Automated tests lock user-visible or contract-level behavior, not incidental implementation details.

## Why

Brittle tests block refactors and get deleted.

## Pass / fail

| Pass | Fail |
|------|------|
| Assert outcomes/API contracts | Assert private method call order only |

## Exceptions

- Characterization tests explicitly labeled while migrating

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Testing Library principles | org | https://testing-library.com/docs/guiding-principles |

## Related

- Notes: `notes/testing-discipline.md`
