# FE-ARCH-003 — Server enforces business rules; UI validates for UX

> Law card only. Teaching content: `notes/server-vs-client-state.md`

| Field | Value |
|-------|-------|
| **Subject** | S09 |
| **Status** | `candidate` |
| **Severity** | `blocker` |
| **Enforcement** | Verifier + Architect |
| **Notes** | `notes/server-vs-client-state.md` |
| **Version** | 0.3.0 |

## Principle

Client checks improve UX only. Authorization and invariants are enforced on the server.

## Why

Clients are bypassable; matches API-005.

## Pass / fail

| Pass | Fail |
|------|------|
| Inline validation + server 4xx with stable error codes | Security or money rules enforced only by hiding UI controls |

## Exceptions

- Purely local calculations with no auth or durable impact

## Citations

| Ref | Type | URL |
|-----|------|-----|
| API-005 | academy | subjects/S05-api-design-contracts/standards/API-005.md |

## Related

- FE-ARCH-001
- Notes: `notes/server-vs-client-state.md`
