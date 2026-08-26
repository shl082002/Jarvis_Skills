# CSS-RESP-003 — Spacing and type from a token scale

> Law card only. Teaching content: `notes/fluid-sizing-tokens-viewports.md`

| Field | Value |
|-------|-------|
| **Subject** | S10 |
| **Status** | `candidate` |
| **Severity** | `major` |
| **Enforcement** | Designer + lint |
| **Notes** | `notes/fluid-sizing-tokens-viewports.md` |
| **Version** | 0.3.0 |

## Principle

Routine spacing, type, and radii come from named tokens/scales — not one-off magic numbers.

## Why

Tokenized rhythm keeps systems coherent; values live in conventions.

## Pass / fail

| Pass | Fail |
|------|------|
| `padding: var(--space-3)` | `margin-top: 13px; padding: 7px 22px` for routine UI |

## Exceptions

- Documented optical ±1–2px
- Third-party chrome

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Design-system token practice | org | Material/Carbon-style scales |

## Related

- Notes: `notes/fluid-sizing-tokens-viewports.md`
