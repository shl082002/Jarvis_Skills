# Note: Server state vs client state

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S09 — React & frontend architecture |
| **Covers** | FE-ARCH-001, FE-ARCH-002, FE-ARCH-003 |
| **Version** | 0.1.0 |
| **Updated** | 2026-08-26 |

## What we extracted

There are two kinds of state in a UI app, and they are not the same job:

1. **Server state** — a *copy* of data the backend owns (users, lists, balances, search results). It can go stale. It needs caching, dedupe, refetch, and invalidation after mutations.
2. **Client / UI state** — data the browser owns for interaction (modal open, unsubmitted draft, selected tab, hover). It does not need a server round-trip to be “true.”

**The UI is a projection**, not the system of record. Mutations go through the API; the client may optimistically update a cache, then reconcile. Client-side checks are UX; **authorization and invariants stay on the server**.

Do not pour server payloads into a generic global client store and hand-roll freshness. That pattern forces you to rebuild what remote-state libraries already solved. Which library you pick is a **convention**; the *classification* is law.

## Mental model

Ask of every piece of data: “If the network died, is this still authoritative?”  
- No → server state (borrow it; keep it fresh).  
- Yes → client state (own it locally).  
- Shareable via link (filters, page) → prefer URL state.

## Do

- Name the owner of each piece of state
- Invalidate or refetch server state after successful mutations
- Keep forms’ ephemeral drafts as client state until submit
- Validate on the client for speed; re-validate on the server for truth

## Don't

- Treat Redux/Zustand as the database for GET responses by default
- Trust `isAdmin` or balances sent only from the client
- Scatter `useEffect(() => fetch…)` as the only architecture for shared remote data

## Examples

### Good

```text
Profile page reads user from a query/cache keyed by userId.
Edit dialog open flag is useState.
Save → POST → invalidate user query → UI refreshes.
```

### Bad

```text
Fetch /api/user once into a giant global store.
Never refetch. Other tabs show stale role forever.
Admin button hidden in CSS; API still allows the action.
```

## Edge cases / judgment

- **Offline-first** products: still classify state; document sync protocol in project context — don’t pretend local is permanent truth without sync.
- **Tiny one-fetch screens**: local state is fine; graduate when a second consumer or mutation appears.
- **Realtime streams**: still server-originated; specialized transport, same classification.

## Citations (receipts only)

| Ref | Why we trust it | URL |
|-----|-----------------|-----|
| React.dev Managing State | Official UI-state teaching | https://react.dev/learn/managing-state |
| React.dev Thinking in React | UI derived from data; minimal state | https://react.dev/learn/thinking-in-react |
| Remote vs UI state practice (2024–26) | Industry split (Query/SWR category) | https://www.developerway.com/posts/react-state-management-2025 |
| API-005 | Server validates | `../standards/API-005.md` (via S05) or cite ID API-005 |
