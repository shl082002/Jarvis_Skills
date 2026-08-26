# CSS-RESP-005 — Fluid type uses clamp with rem; respect zoom

> Law card only. Teaching content: `notes/fluid-sizing-tokens-viewports.md`

| Field | Value |
|-------|-------|
| **Subject** | S10 |
| **Status** | `candidate` |
| **Severity** | `major` |
| **Enforcement** | Verifier (zoom check) |
| **Notes** | `notes/fluid-sizing-tokens-viewports.md` |
| **Version** | 0.3.0 |

## Principle

Fluid typography uses clamp with a rem component in the middle term. Do not size body text with naked viewport units. Keep max/min modest (~≤2.5×).

## Why

vw-only type fights user font settings and accessibility.

## Pass / fail

| Pass | Fail |
|------|------|
| `clamp(1rem, 0.9rem + 0.5vw, 1.25rem)` passes zoom checks | `font-size: 4vw` on body/copy |

## Exceptions

- Decorative display type with accessible alternatives

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Chrome fluid-scaling | org | https://github.com/GoogleChrome/modern-web-guidance/blob/main/skills/modern-web-guidance/guides/user-experience/fluid-scaling.md |
| MDN clamp | official-doc | https://developer.mozilla.org/en-US/docs/Web/CSS/clamp |

## Related

- Notes: `notes/fluid-sizing-tokens-viewports.md`
