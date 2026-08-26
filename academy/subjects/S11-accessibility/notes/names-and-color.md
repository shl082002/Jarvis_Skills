# Note: Names, labels & color

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S11 — Accessibility |
| **Covers** | A11Y-004, A11Y-005 |
| **Version** | 0.1.0 |
| **Updated** | 2026-08-26 |

## What we extracted

**Name everything that means something.** Images and icon-only controls need an
accessible name (`alt`, `aria-label`, or visible text). Decorative images use
`alt=""`. An SVG icon inside `<button>Delete</button>` is already named by the
button text.

**Color is never the only channel.** Error/success/selection must also use text,
icons, or patterns. Red-vs-green dots alone fail users with color-vision
deficiency and fail WCAG 1.4.1 intent.

## Mental model

Ask: “If this were grayscale and a screen reader spoke the tree, would the meaning survive?”

## Do

- Meaningful `alt`; empty `alt` for pure decoration
- Pair color with text/icon for status
- Label icon-only buttons

## Don't

- `<img src="status.png">` with no alt
- Status conveyed only by hue

## Examples

### Good

```html
<img src="chart.png" alt="Revenue by month, rising through June" />
<button aria-label="Close dialog"><IconX /></button>
<span class="error">Email is required</span> <!-- + red border -->
```

### Bad

```html
<img src="status-red.png" />
<button><IconTrash /></button>
<!-- fail = red dot only -->
```

## Edge cases / judgment

- Charts should expose a data table or textual summary when color encodes values.
- Contrast of text/icons is separate (still required) — this note is about *channel*, not contrast ratios alone.

## Citations (receipts only)

| Ref | Why we trust it | URL |
|-----|-----------------|-----|
| WAI principles | Perceivable | https://www.w3.org/WAI/fundamentals/accessibility-principles/ |
| WCAG 1.4.1 Use of Color | Spec | https://www.w3.org/WAI/WCAG22/Understanding/use-of-color |
| web.dev Learn Accessibility | Org curriculum | https://web.dev/learn/accessibility |
