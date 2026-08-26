# Note: Boundaries & coupling

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S14 — System design & service boundaries |
| **Covers** | SYS-001…004 |
| **Version** | 0.1.0 |

## What we extracted

**Every table/API has an owner.** Shared “grab bag” modules that everyone
mutates become unowned correctness holes.

**Cross-boundary interaction is contractual.** Schemas, error shapes, and
auth expectations are explicit — not tribal knowledge in one engineer’s head.

**Prefer events over hidden direct coupling.** Side effects that other systems
must learn about should be published; silent cross-imports of private
internals are a smell.

**Assume you will scale out.** Prefer stateless request handlers and externalize
session/state when concurrency will matter. Optimize later with measurements
(**S15**), but do not design for a single sticky process by accident.

## Mental model

Boundaries are product decisions encoded as architecture.

## Do

- Name the owning service/module for each aggregate
- Version public contracts
- Broadcast state changes via events when multiple consumers care

## Don't

- Reach into another service’s database “just this once”
- Import private internals across apps
- Store critical mutable state only in one process memory without a plan

## Citations (receipts only)

| Ref | Why | URL |
|-----|-----|-----|
| EVT-001 | Event propagation | academy S02 |
| API-001 | Contracts | academy S05 |
