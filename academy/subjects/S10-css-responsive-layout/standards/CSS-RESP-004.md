# CSS-RESP-004 — Media queries for pages; container queries for reusable components

> Law card only. Teaching content: `notes/media-vs-container-queries.md`

| Field | Value |
|-------|-------|
| **Subject** | S10 |
| **Status** | `candidate` |
| **Severity** | `major` |
| **Enforcement** | Designer + Builder |
| **Notes** | `notes/media-vs-container-queries.md` |
| **Version** | 0.3.0 |

## Principle

Use viewport media queries for page structure; use container queries for reusable components that must adapt to their slot.

## Why

Viewport-only cards break in narrow rails on wide screens.

## Pass / fail

| Pass | Fail |
|------|------|
| Shell `@media`; card `@container` | Card assumes full viewport and breaks in a sidebar |

## Exceptions

- Simple pages without a component library may stay media-only
- Document fallbacks

## Citations

| Ref | Type | URL |
|-----|------|-----|
| MDN container queries | official-doc | https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_containment/Container_queries |

## Related

- Notes: `notes/media-vs-container-queries.md`
