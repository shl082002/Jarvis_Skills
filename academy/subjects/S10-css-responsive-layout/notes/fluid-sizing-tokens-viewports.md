# Note: Fluid sizing, tokens & responsive adaptation

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S10 — CSS & responsive layout |
| **Covers** | CSS-RESP-001, CSS-RESP-002, CSS-RESP-003, CSS-RESP-005 |
| **Version** | 0.1.0 |
| **Updated** | 2026-08-26 |

## What we extracted

**Layout and type should flex with context.** Prefer relative/fluid units
(`rem`, `%`, `fr`, `ch`, `cq*`, `clamp`) for structure and typography. Fixed `px`
is fine for borders, hairlines, icon boxes — not for “the main column is 743px.”

**Tokens beat magic numbers.** Spacing, type ramp, and radii come from a named
scale (4/8pt grids are common). Feature CSS should not invent `13px` / `7px 22px`
for routine rhythm. Exact token values are project convention; *using a scale* is law.

**Fluid type:** use `clamp(min, preferred, max)` where preferred includes `rem`
(optionally `+ vw` or `+ cqi`). Naked `font-size: 4vw` fights user zoom and root
font settings. Keep max roughly ≤ 2.5× min so zoom stays usable.

**Viewports:** core flows must work across the project’s declared viewport matrix
(compact / medium / expanded — define numbers in conventions). No accidental
horizontal scroll from desktop-only fixed widths on primary journeys.

## Mental model

- **Page shell** cares about the viewport.
- **Reusable card** cares about the *container* it sits in (see companion note).
- **Token** = named intent (`--space-3`), not a raw whim.

## Do

- `width: min(100%, 65ch)`; gaps from tokens
- Verify primary flows at each matrix width + ~200% zoom
- Mix `rem` into fluid type middle terms

## Don't

- Ban all `px` (false law)
- Body text sized only in viewport units
- One-off spacing literals scattered through features

## Examples

### Good

```css
.main { width: min(100%, 65ch); gap: var(--space-md); }
.title { font-size: clamp(1rem, 0.9rem + 0.5vw, 1.25rem); }
.hairline { border: 1px solid var(--border); }
```

### Bad

```css
.main { width: 743px; margin-left: 37px; }
.hero { font-size: 4vw; }
.card { padding: 13px 7px; }
```

## Edge cases / judgment

- Dense admin tables may scroll horizontally if an accessible alternative exists.
- Optical ±1–2px tweaks are OK when noted beside the token use.
- Marketing “pixel perfect” locks need Designer sign-off and still shouldn’t break zoom for body copy.

## Citations (receipts only)

| Ref | Why we trust it | URL |
|-----|-----------------|-----|
| web.dev Learn Responsive Design | Org curriculum | https://web.dev/learn/design |
| MDN CSS values / clamp | Official CSS | https://developer.mozilla.org/en-US/docs/Web/CSS/clamp |
| Chrome fluid-scaling guidance | rem + clamp; ≤2.5× | https://github.com/GoogleChrome/modern-web-guidance/blob/main/skills/modern-web-guidance/guides/user-experience/fluid-scaling.md |
| Material spacing practice | Tokenized rhythm | (org design systems) |
