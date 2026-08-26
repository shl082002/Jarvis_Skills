> Bibliography / allowlist only. Teaching content lives in `notes/` — do not assign external reading as the lesson.

# S10 — Research sources

## 1. Formal / official

| Source | Why |
|--------|-----|
| [MDN — CSS container queries](https://developer.mozilla.org/en-US/docs/Web/CSS/CSS_containment/Container_queries) | Spec-aligned: components adapt to container, not only viewport |
| [web.dev — Learn Responsive Design](https://web.dev/learn/design) | Google curriculum: flexible layouts, responsive components |
| [MDN — clamp()](https://developer.mozilla.org/en-US/docs/Web/CSS/clamp) | Fluid sizing primitive |

## 2. Established engineering orgs

| Source | Why |
|--------|-----|
| [GoogleChrome modern-web-guidance — fluid scaling](https://github.com/GoogleChrome/modern-web-guidance/blob/main/skills/modern-web-guidance/guides/user-experience/fluid-scaling.md) | `cqi` + `clamp`; max ≤ 2.5× min for zoom/a11y |
| Material Design 3 spacing tokens / 4dp–8dp grids | Tokenized spacing rhythm (convention maps values) |

## 3. Expert practice

| Source | Why |
|--------|-----|
| Smashing / industry fluid-type guidance | rem in `clamp()` middle term; never lone `vw` for `font-size` |
| Intrinsic layouts (Jen Simmons / CSS Grid era) | Prefer grid/flex that reflows without brittle breakpoints |

## Non-goals

- Forbidding `px` entirely
- Mandating container queries on every element
