# Note: Media queries vs container queries

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S10 — CSS & responsive layout |
| **Covers** | CSS-RESP-004 |
| **Version** | 0.1.0 |
| **Updated** | 2026-08-26 |

## What we extracted

Two different questions:

1. **How wide is the screen / window?** → **viewport media queries**  
   Use for page chrome: nav pattern, multi-column shells, app rail vs stacked.
2. **How wide is *this component’s* parent?** → **container queries** (+ `cqi` / `cqb`)  
   Use for reusable cards, tiles, modules that appear in a wide main column *and*
   a narrow sidebar.

Viewport-only card CSS breaks when the same card is dropped into a 280px rail —
the viewport may still be “desktop.” Container queries make design-system pieces
portable.

Declare containment (`container-type: inline-size`), then `@container` rules or
container units. Provide `@supports` / fallback layouts where needed.

## Mental model

Media query = *environment*. Container query = *slot the component was placed in*.

## Do

- Shell breakpoints with `@media`
- Card/tile adaptation with `@container`
- Name containers when multiple ancestors could match

## Don't

- Assume every component should see the full viewport width
- Require container queries on one-off simple pages (media-only is fine)

## Examples

### Good

```css
.shell { /* page */
  display: grid;
}
@media (width >= 64rem) {
  .shell { grid-template-columns: 16rem 1fr; }
}

.rail { container-type: inline-size; }
@container (width > 40rem) {
  .card { display: grid; grid-template-columns: 1fr 1fr; }
}
```

### Bad

```css
/* Card always becomes 2-col on “tablet viewport” even inside a narrow rail */
@media (min-width: 768px) {
  .card { display: grid; grid-template-columns: 1fr 1fr; }
}
```

## Edge cases / judgment

- If the team has no reusable component library yet, media queries alone are acceptable.
- Unsupported engines need documented fallbacks — don’t strand layout.

## Citations (receipts only)

| Ref | Why we trust it | URL |
|-----|-----------------|-----|
| MDN Container queries | Spec-aligned teaching | https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_containment/Container_queries |
| Chrome fluid-scaling | cqi + clamp in components | https://github.com/GoogleChrome/modern-web-guidance/blob/main/skills/modern-web-guidance/guides/user-experience/fluid-scaling.md |
| web.dev responsive components | Org curriculum | https://web.dev/learn/design |
