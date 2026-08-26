# S02 — Deterministic systems (idempotency, replay, events)

> Status: **active** · Tier: **A**  
> Registry: `academy/registry.yaml` → `S02`

## Mission

Own **repeatable behavior** in stateful systems: retries must not double-apply,
replays must reproduce outcomes, and material transitions leave an auditable trail.
Language- and product-agnostic.

## In scope

- Idempotent commands and handlers
- Replay / reconstruction of state from an ordered event or command log
- Atomic multi-step writes (all-or-nothing application of a unit of work)
- Correlation of related events
- Avoiding hidden non-determinism on critical paths (unordered iteration, random
  tie-breaks that affect outcomes)

## Out of scope

- Domain matching engines, ledgers, wallets → project `context/standards/`
- Transport choice (Kafka vs Redis Streams) → project STACK / conventions
- Git determinism → **S03**

## Employees

| Role | Employee | Must know | Must enforce |
|------|----------|-----------|--------------|
| Owner | Architect | event/command model | design reviews |
| Builder | FRIDAY | idempotency keys, txn boundaries | implementation |
| Enforcer | EDITH | replay + concurrency tests | slice gates |

## Verification layers

- [x] Golden replay tests where the domain has an event/command log
- [x] Duplicate-request tests for mutating APIs
- [ ] LLM review — only for novel concurrency designs

## First standards

See [STANDARD-SLOTS.md](./STANDARD-SLOTS.md).

## Scout readiness

`SOURCES.md` reserved. Prefer specs and official docs; never project PRDs inside the kit.
