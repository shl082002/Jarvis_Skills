# S14 — System design & service boundaries

> Status: **active** · Tier: **C**

## Mission

Own **portable system shape**: clear module/service boundaries, explicit
contracts, event-driven coupling over hidden calls, and horizontal-scale-minded
defaults. Product topology lives in project context / ADRs.

## In scope

- Boundary ownership (who owns which data/API)
- Explicit contracts between services/modules
- Prefer events over hidden direct coupling
- Stateless/scale-friendly defaults where practical

## Out of scope

- Specific cloud product choices → **S17** / STACK
- Domain ledger rules → project context
- UI composition → **S09**

## Employees

| Role | Employee | Enforce |
|------|----------|---------|
| Owner | Architect | design / ADR |
| Enforcer | Architect | rejects dangerous coupling |
