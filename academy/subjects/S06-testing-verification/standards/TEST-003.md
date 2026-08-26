# TEST-003 — Critical paths have automated coverage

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

Auth, durable writes, and public contracts ship with automated tests for happy path and key failure.

## Why

Untested money/auth paths fail in production first.

## Pass / fail

| Pass | Fail |
|------|------|
| Critical module has tests | No tests on new durable write path |

## Exceptions

- Prototypes behind flags with explicit skip — remove before enable

## Citations

| Ref | Type | URL |
|-----|------|-----|
| verify-live | skill | skills/verify-live |

## Related

- Notes: `notes/testing-discipline.md`
