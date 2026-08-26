# Note: Single source of truth & composition

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S09 — React & frontend architecture |
| **Covers** | FE-ARCH-004, FE-ARCH-005 |
| **Version** | 0.1.0 |
| **Updated** | 2026-08-26 |

## What we extracted

For **each** piece of UI state, choose one owner. If two components must stay in
sync, **lift** that state to their closest common parent (or one agreed store) and
pass data down / events up. **Derive** filtered lists and totals — do not store
the same fact twice.

Build from small composed parts. A “god component” that owns routing, fetching,
forms, and layout in one file raises change cost. Global stores are for truly
cross-cutting client state — not the default dump for everything.

## Mental model

React’s own workflow: static tree → find *minimal* state → place it → inverse data flow.
If you can compute it from existing state/props, it is not state.

## Do

- Lift shared state once; children receive props + callbacks
- Prefer composition (page = header + filters + results)
- Keep stores sparse and purpose-built

## Don't

- Duplicate `query` in SearchBar and Results so they can drift
- Create `AppContext` that holds every string in the product
- Colocate unrelated concerns in a 2k-line page file as the steady state

## Examples

### Good

```text
Parent owns filterText; Results render filter(items, filterText).
```

### Bad

```text
SearchBar keeps filterText; Results keeps filterText; they update independently.
```

## Edge cases / judgment

- Optimistic UI may temporarily diverge — must reconcile to server truth.
- Prototypes may be messy; harden structure before calling a slice done.

## Citations (receipts only)

| Ref | Why we trust it | URL |
|-----|-----------------|-----|
| React.dev Sharing State | Lift to common parent | https://react.dev/learn/sharing-state-between-components |
| React.dev Thinking in React | Minimal state, computed values | https://react.dev/learn/thinking-in-react |
| React.dev Managing State | Official state placement | https://react.dev/learn/managing-state |
