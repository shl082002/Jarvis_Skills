# Note: API contracts, gateway & push updates

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S05 — API design & contracts |
| **Covers** | API-001, API-002, API-003, API-004, API-005, WS-001 |
| **Version** | 0.1.0 |
| **Updated** | 2026-08-26 |

## What we extracted

**Mutate on request/response; broadcast on push.** REST/HTTP (or equivalent)
handles writes. WebSocket/SSE (when the product is realtime) carries updates.
Don’t make an unauthenticated socket the primary write API by default.

**Stable error envelope:** `{ error: { code, message } }` for JSON APIs. Clients
must not scrape free-form strings as the contract.

**Gateway is the edge** — auth, TLS, routing, rate limits. Domain rules and
durable writes live in domain services.

**Contracts outlive handlers.** Published shapes are versioned; breaking changes
need migration or a new version. Additive fields are preferred.

**Never trust the client.** Server validates auth and invariants on every
mutation. Client checks are UX only.

**Live UIs prefer push over polling** as the *primary* freshness path when
realtime matters. Initial snapshot via REST is fine; interval-poll-as-architecture
is not.

## Mental model

The URL and event schema are product surface area. Treat them like public APIs —
because they are.

## Do

- POST → 201 → push `resource.updated`
- One error shape across services
- Contract tests / golden fixtures for public routes
- Re-validate on the server always

## Don't

- Business logic in the gateway
- Rename JSON fields mid-sprint without a version plan
- Trust client-sent `is_admin` / balances
- Poll every second as the only live update mechanism

## Examples

### Good

```text
POST /items → 201
WS: item.created
{ "error": { "code": "NOT_FOUND", "message": "Item does not exist." } }
```

### Bad

```text
Gateway writes to the system of record
{ "detail": "oops" } on one service, { "message": "Error" } on another
setInterval(fetch, 1000) as sole live path
```

## Edge cases / judgment

- Products without realtime needs: WS-001 is N/A — don’t force sockets.
- Collaborative CRDT/socket-write designs: document in project context.
- Health endpoints may return plain `ok`.

## Citations (receipts only)

| Ref | Why we trust it | URL |
|-----|-----------------|-----|
| Judgment modules 9 / 13 | APIs & contracts | assets/learning |
| Kit coding standards | Error envelope | house standards |
| WS-001 / EVT-001 | Related Academy law | subject `standards/` folders / registry IDs |
