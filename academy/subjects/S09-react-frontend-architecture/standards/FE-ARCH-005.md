# FE-ARCH-005 — Prefer composition; avoid god components

> Law card only. Teaching content: `notes/single-source-and-composition.md`

| Field | Value |
|-------|-------|
| **Subject** | S09 |
| **Status** | `candidate` |
| **Severity** | `minor` |
| **Enforcement** | Code review |
| **Notes** | `notes/single-source-and-composition.md` |
| **Version** | 0.3.0 |

## Principle

Compose small parts. Global stores only for truly cross-cutting client state.

## Why

God components and mega-contexts raise change and re-render cost.

## Pass / fail

| Pass | Fail |
|------|------|
| Page composes narrow sections with clear owners | Single 2k-line file / one Context for everything as steady state |

## Exceptions

- Short-lived prototypes — harden before slice done

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Thinking in React | official-doc | https://react.dev/learn/thinking-in-react |

## Related

- FE-ARCH-004
- Notes: `notes/single-source-and-composition.md`
