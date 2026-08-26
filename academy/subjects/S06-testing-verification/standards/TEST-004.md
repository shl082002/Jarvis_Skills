# TEST-004 — Failing tests state intent clearly

> Law card only. Teaching content: `notes/testing-discipline.md`

| Field | Value |
|-------|-------|
| **Subject** | S06 |
| **Status** | `approved` |
| **Severity** | `minor` |
| **Enforcement** | Builder + Verifier |
| **Notes** | `notes/testing-discipline.md` |
| **Version** | 0.5.0 |

## Principle

Test names and assertion messages explain the expected behavior.

## Why

Opaque failures waste Verifier time.

## Pass / fail

| Pass | Fail |
|------|------|
| Named intent in test title | `test('works')` with silent assert |

## Exceptions

- Generated snapshots with accompanying behavioral test

## Citations

| Ref | Type | URL |
|-----|------|-----|
| xUnit patterns | practice | readable failures |

## Related

- Notes: `notes/testing-discipline.md`
