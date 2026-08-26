# Note: Errors & observability

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S07 — Error handling & observability |
| **Covers** | OBS-001…004 |
| **Version** | 0.1.0 |

## What we extracted

**Errors at boundaries are structured.** Prefer a stable `code` plus a human
`message` (and optional details) so clients and operators can act. Bare strings
and empty catches hide failures.

**Never swallow.** Catch only to enrich, translate, or recover deliberately.
Empty `catch {}` / ignored promises are defects.

**Logs need context.** Include request/correlation IDs (or equivalent) so a
single user failure can be traced across services.

**Critical paths must fail loudly enough to detect.** Auth, money-adjacent,
settlement, and public write APIs cannot fail silently without a log/metric/alert
path. Tooling choice is convention; detectability is law.

## Mental model

If nobody can see it failed, it did not fail safely — it failed secretly.

## Do

- Typed/custom errors with codes at handler edges
- `.catch` / try-catch that log or rethrow
- Propagate correlation IDs on outbound calls when present

## Don't

- Empty catch blocks
- `console.log(error)` without request context on critical paths
- Return 200 with an error body that no monitor watches

## Citations (receipts only)

| Ref | Why | URL |
|-----|-----|-----|
| Google SRE book (monitoring) | Detectability | https://sre.google/sre-book/monitoring-distributed-systems/ |
| CQ-002 | Typed errors | academy S01 |
