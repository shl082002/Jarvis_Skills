# CSS-RESP-002 — Layouts adapt across target viewports

> Law card only. Teaching content: `notes/fluid-sizing-tokens-viewports.md`

| Field | Value |
|-------|-------|
| **Subject** | S10 |
| **Status** | `candidate` |
| **Severity** | `major` |
| **Enforcement** | Verifier (viewport matrix) |
| **Notes** | `notes/fluid-sizing-tokens-viewports.md` |
| **Version** | 0.3.0 |

## Principle

Primary layouts stay usable across the project’s declared viewport matrix. No accidental horizontal scroll on core flows from desktop-only widths.

## Why

Adaptation is law; exact breakpoints are convention.

## Pass / fail

| Pass | Fail |
|------|------|
| Core flows verified at compact/medium/expanded | Desktop-only layout that overflows on small widths with no alternative |

## Exceptions

- Dense tables with intentional scroll + accessible alternative
- Print CSS

## Citations

| Ref | Type | URL |
|-----|------|-----|
| web.dev responsive | official-org | https://web.dev/learn/design |

## Related

- Notes: `notes/fluid-sizing-tokens-viewports.md`
