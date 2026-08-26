# Note: Determinism, atomicity & events

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S02 — Deterministic systems |
| **Covers** | DET-001, DET-002, DET-003, DET-004, EVT-001 |
| **Version** | 0.1.0 |
| **Updated** | 2026-08-26 |

## What we extracted

**Replay equality.** If a path claims determinism, the same ordered inputs against
the same initial state must yield the same outcomes (canonical serialization OK).
Wall-clock may appear on events; it must not decide *who wins*.

**Atomic units of work.** Multi-step durable writes (rows + outbox/events) commit
or roll back together. Half-applied “success” is a defect.

**Correlate the story.** Related events share correlation (and causation where
useful) so a workflow can be reconstructed after failure.

**No hidden non-determinism on critical paths.** Unordered map iteration, random
tie-breaks, or racing external reads mid-decision break replay and audits.

**Material changes emit events.** Cross-boundary reactions prefer append-only
events over hidden direct DB coupling. Heartbeats are not audit events.

## Mental model

If you can’t replay it or explain the chain, you can’t trust it in production.

## Do

- Golden replay tests for claimed-deterministic processors
- Transactions / outbox for multi-write units
- `correlation_id` on workflow events
- Explicit sort keys / sequence numbers for ties

## Don't

- Depend on dict iteration order for outcomes
- Write A, crash, leave B/event missing while telling the client OK
- Fire-and-forget domain events with only timestamps

## Examples

### Good

```text
fixture + command stream → outcomes.json (bit-identical on rerun)
begin → write A + B + event → commit
```

### Bad

```text
random.choice(tied_candidates) affects durable result
Success response after only the first of two required writes
```

## Edge cases / judgment

- Eventual read models OK if rebuildable from source of truth.
- Best-effort analytics must not block or fake the primary commit.
- Explicitly randomized product features need recorded seed/choice.

## Citations (receipts only)

| Ref | Why we trust it | URL |
|-----|-----------------|-----|
| Judgment — reliability / events | Kit teach cards | assets/learning modules 1, 5, 13 |
| Outbox / transactional messaging | Industry practice | (pattern) |
