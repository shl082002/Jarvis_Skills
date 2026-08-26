# TEST-002 — Tests are deterministic

> Law card only. Teaching content: `notes/testing-discipline.md`

| Field | Value |
|-------|-------|
| **Subject** | S06 |
| **Status** | `approved` |
| **Severity** | `blocker` |
| **Enforcement** | Builder + Verifier |
| **Notes** | `notes/testing-discipline.md` |
| **Version** | 0.5.0 |

## Principle

Tests do not depend on wall-clock, unordered sets, or live network unless explicitly controlled.

## Why

Flakes train teams to ignore CI.

## Pass / fail

| Pass | Fail |
|------|------|
| Time/network faked or isolated | Intermittent sleep/race-based passes |

## Exceptions

- Documented integration suites with retry policy — still prefer isolation

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Industry flake guidance | practice | control time/IO |

## Related

- Notes: `notes/testing-discipline.md`
