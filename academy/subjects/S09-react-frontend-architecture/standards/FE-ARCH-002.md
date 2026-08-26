# FE-ARCH-002 — Separate server state from client/UI state

> Law card only. Teaching content: `notes/server-vs-client-state.md`

| Field | Value |
|-------|-------|
| **Subject** | S09 |
| **Status** | `candidate` |
| **Severity** | `major` |
| **Enforcement** | Builder + Verifier |
| **Notes** | `notes/server-vs-client-state.md` |
| **Version** | 0.3.0 |

## Principle

Classify state before storing it: staleable remote data vs browser-owned UI state. Do not dump server payloads into a generic client store as the default.

## Why

Remote data needs freshness/invalidation; UI state does not. Mixing them recreates broken caches.

## Pass / fail

| Pass | Fail |
|------|------|
| Server data in a query/cache layer; dialog open in local UI state | All GET responses living forever in one global store with hand-rolled refetch |

## Exceptions

- Tiny one-fetch screens may use local state until a second consumer appears

## Citations

| Ref | Type | URL |
|-----|------|-----|
| React Managing State | official-doc | https://react.dev/learn/managing-state |
| Remote vs UI state practice | expert | https://www.developerway.com/posts/react-state-management-2025 |

## Related

- FE-ARCH-001
- Notes: `notes/server-vs-client-state.md`
