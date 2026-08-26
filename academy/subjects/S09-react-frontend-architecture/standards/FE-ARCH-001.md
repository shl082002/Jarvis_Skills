# FE-ARCH-001 — UI is not the system of record

> Law card only. Teaching content: `notes/server-vs-client-state.md`

| Field | Value |
|-------|-------|
| **Subject** | S09 |
| **Status** | `candidate` |
| **Severity** | `blocker` |
| **Enforcement** | Architect + Verifier |
| **Notes** | `notes/server-vs-client-state.md` |
| **Version** | 0.3.0 |

## Principle

The UI projects server/domain data; it must not become a silent second database of business truth.

## Why

Clients reconnect and multiplayer diverge when the browser invents durable domain truth.

## Pass / fail

| Pass | Fail |
|------|------|
| Mutations via API; UI refreshes from authoritative data | Domain outcomes computed only in client store with no server reconcile |

## Exceptions

- Offline-first with documented sync in project context
- Purely local tools with no backend

## Citations

| Ref | Type | URL |
|-----|------|-----|
| React Thinking in React | official-doc | https://react.dev/learn/thinking-in-react |
| API-005 | academy | subjects/S05-api-design-contracts/standards/API-005.md |

## Related

- FE-ARCH-002
- FE-ARCH-003
- Notes: `notes/server-vs-client-state.md`
