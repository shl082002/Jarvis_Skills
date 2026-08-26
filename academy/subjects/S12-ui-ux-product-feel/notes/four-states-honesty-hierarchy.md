# Note: Four UI states, next action & honest copy

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S12 — UI/UX & product feel |
| **Covers** | UX-001, UX-002, UX-003, UX-004, UX-005 |
| **Version** | 0.1.0 |
| **Updated** | 2026-08-26 |

## What we extracted

Every data-backed view has **four states**, not one pretty mock:

1. **Loading** — system status visible (spinner for short waits; skeleton when layout will take longer). Sub-~100ms may skip a flash.
2. **Empty** — explain what belongs here and offer a **clear next action** (CTA). Blank panels make users wonder if the app is broken or still loading (NN/g).
3. **Error** — plain language, what failed, **recovery** (retry / fix field). Not raw `ERR_FOO_42` alone. Map API codes at the edge.
4. **Loaded** — the happy path.

**Every screen answers “what next?”** Primary action is visually primary; secondary
actions stay quieter (one job per view).

**Copy is honest.** No fake scarcity, reset timers, or unverifiable claims. Match
the real system state (visibility of status + match the real world).

## Mental model

Design the failure and first-run paths with the same care as the demo path.
Trust is UX.

## Do

- Checklist: loading / empty / error / loaded before shipping a view
- One primary CTA; quieter secondary
- Human error strings + recovery

## Don't

- `return null` while fetching or on error
- Three equal loud buttons
- “Offer ends in 00:59” that resets on refresh

## Examples

### Good

```text
Empty portfolio → “Browse markets” primary button
Error → “Couldn’t save — check connection.” [Retry]
```

### Bad

```text
White screen on failure
Only ERR_INTERNAL_FOO_42
Fake countdown urgency
```

## Edge cases / judgment

- Success/terminal screens may only offer “Done / Back.”
- Admin debug panels may show codes *in addition to* plain language.
- Games/fiction that deceive must be labeled as such.

## Citations (receipts only)

| Ref | Why we trust it | URL |
|-----|-----------------|-----|
| NN/g 10 heuristics | Industry baseline | https://www.nngroup.com/articles/ten-usability-heuristics/ |
| NN/g empty states | Empty ≠ blank | https://www.nngroup.com/articles/empty-state-interface-design/ |
| NN/g visibility of status | Heuristic #1 | https://www.nngroup.com/articles/visibility-system-status/ |
| Kit charter | Honest copy / next action | JARVIS.md product-feel |
