# Note: Semantic controls, keyboard & focus

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S11 — Accessibility |
| **Covers** | A11Y-001, A11Y-002, A11Y-003 |
| **Version** | 0.1.0 |
| **Updated** | 2026-08-26 |

## What we extracted

**Use the platform.** Buttons, links, and inputs should be real `<button>`,
`<a href>`, `<input>`, etc. Native elements already provide focus order, keyboard
activation, and roles. Rebuilding them with `<div onClick>` is the #1 self-inflicted
a11y wound unless you fully implement a **WAI-ARIA APG** pattern.

**Keyboard is not optional.** Primary journeys (navigate, submit, dismiss, core
create/edit) must work with keyboard alone. Drag-only essential actions need an
alternate.

**Focus must be seen.** When a control receives keyboard focus, show a visible
indicator (WCAG 2.4.7). Sticky headers, cookie banners, and chat widgets must not
**entirely** hide the focused control (WCAG 2.4.11 AA — added in 2.2 because modern
sticky UI broke older pages). `outline: none` without a `:focus-visible`
replacement is a defect.

Default Academy bar: **WCAG 2.2 Level AA** unless project context raises it.

## Mental model

If a mouse user can do it, a keyboard user must be able to do it for primary flows.
If you can’t see focus, you can’t drive the page.

## Do

- Prefer native controls; wrap them in design-system primitives
- Tab → activate with Enter/Space → Esc closes → focus restore on dialogs
- Provide `:focus-visible` styles with adequate contrast

## Don't

- Strip outlines globally
- Icon-only `<div>` click targets with no name and no keyboard path
- Trap focus incorrectly or lose it when closing overlays

## Examples

### Good

```html
<button type="button">Save</button>
```

```css
:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
```

### Bad

```html
<div onclick="save()">Save</div>
```

```css
* { outline: none; }
```

## Edge cases / judgment

- Custom Dialog / Combobox / Tabs: follow APG — don’t invent roles from memory.
- AAA Focus Appearance is optional unless the product raises the bar.
- Canvas/drawing tools need a documented alternate input path.

## Citations (receipts only)

| Ref | Why we trust it | URL |
|-----|-----------------|-----|
| WCAG 2.2 | Normative | https://www.w3.org/TR/WCAG22/ |
| 2.4.7 Focus Visible | Understanding | https://www.w3.org/WAI/WCAG22/Understanding/focus-visible |
| 2.4.11 Focus Not Obscured | Understanding | https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum |
| WAI-ARIA APG | Widget patterns | https://www.w3.org/WAI/ARIA/apg/patterns/ |
| web.dev Learn Accessibility | Org curriculum | https://web.dev/learn/accessibility |
