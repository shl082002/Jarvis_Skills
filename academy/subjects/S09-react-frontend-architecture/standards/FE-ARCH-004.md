# FE-ARCH-004 — One source of truth per state; lift shared state

> Law card only. Teaching content: `notes/single-source-and-composition.md`

| Field | Value |
|-------|-------|
| **Subject** | S09 |
| **Status** | `candidate` |
| **Severity** | `major` |
| **Enforcement** | Builder + review |
| **Notes** | `notes/single-source-and-composition.md` |
| **Version** | 0.3.0 |

## Principle

Each UI state has one owner. Shared needs → lift to common parent (or one store); derive the rest.

## Why

Duplicated state desyncs; React’s core teaching.

## Pass / fail

| Pass | Fail |
|------|------|
| Parent owns filter; children get props/callbacks; list is computed | Two components each keep a copy of the same query that can drift |

## Exceptions

- Optimistic UI that reconciles to server truth

## Citations

| Ref | Type | URL |
|-----|------|-----|
| React Sharing State | official-doc | https://react.dev/learn/sharing-state-between-components |
| Thinking in React | official-doc | https://react.dev/learn/thinking-in-react |

## Related

- FE-ARCH-005
- Notes: `notes/single-source-and-composition.md`
