# CSS-RESP-001 — Fluid/relative sizing; px only with reason

> Law card only. Teaching content: `notes/fluid-sizing-tokens-viewports.md`

| Field | Value |
|-------|-------|
| **Subject** | S10 |
| **Status** | `candidate` |
| **Severity** | `major` |
| **Enforcement** | Designer + Verifier |
| **Notes** | `notes/fluid-sizing-tokens-viewports.md` |
| **Version** | 0.3.0 |

## Principle

Prefer relative/fluid units for layout and type. Fixed px only with a clear reason (borders, hairlines, icons).

## Why

Unjustified magic widths fight zoom and reuse; banning all px is false law.

## Pass / fail

| Pass | Fail |
|------|------|
| `min(100%, 65ch)` + token gaps; 1px borders OK | Main column hard-coded to an arbitrary pixel width |

## Exceptions

- Canvas/SVG coordinates
- Designer-signed pixel locks that still respect body zoom

## Citations

| Ref | Type | URL |
|-----|------|-----|
| web.dev responsive | official-org | https://web.dev/learn/design |

## Related

- Notes: `notes/fluid-sizing-tokens-viewports.md`
