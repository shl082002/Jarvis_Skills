# Note: Fail fast & honest errors

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S01 — Code quality |
| **Covers** | CQ-001, CQ-002 |
| **Version** | 0.1.0 |
| **Updated** | 2026-08-26 |

## What we extracted

**Fail fast at the boundary.** Validate inputs at function/handler/module edges
before side effects. Late failures waste work and leave partial state.

**Never swallow errors.** An empty `catch` hides the truth from operators and
Verifier. Caught errors must be logged, translated into a typed error for the
caller, or explicitly marked best-effort with a documented reason.

## Mental model

Bad data dies at the gate. Bad outcomes are visible, not silent.

## Do

- Guard clauses / schema checks before work
- Typed errors with codes where APIs are involved
- Log best-effort side-channel failures without pretending success of the core path

## Don't

- Deep call stacks that NPE on bad input
- `catch (_) {}` on critical writes
- Return success when the durable write failed

## Examples

### Good

```text
if (!userId) throw ValidationError("USER_REQUIRED")
try { await notify() } catch (e) { logger.warn("notify_failed", { e }) }
```

### Bad

```text
doWork(maybeNull) // boom 200 lines later
try { await criticalWrite() } catch (_) {}
```

## Edge cases / judgment

- Streaming parsers may accept partial input by design — document it.
- Abort/cancellation errors can be the happy path for cancelled work.

## Citations (receipts only)

| Ref | Why we trust it | URL |
|-----|-----------------|-----|
| Kit coding standards | Fail-fast / no silent catch | house agent-behavior |
| verify-live skill | Observed failure > assumed success | skills/verify-live |
