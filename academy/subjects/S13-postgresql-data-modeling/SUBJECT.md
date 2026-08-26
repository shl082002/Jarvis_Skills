# S13 — PostgreSQL & data modeling

> Status: **active** · Tier: **B**

## Mission

Own **portable relational data discipline**: versioned schema change, constraints
in the database, transactional multi-row invariants, and indexes that match
declared access patterns. Engine choice nuances are convention.

## In scope

- Versioned migrations
- DB constraints for real invariants
- Transactions for multi-statement invariants
- Indexes tied to known queries

## Out of scope

- Vendor lock-in preferences → STACK / conventions
- Ledger domain semantics → project `context/standards/`
- Full query planner tuning → **S15**

## Employees

| Role | Employee | Enforce |
|------|----------|---------|
| Owner | Architect | schema design |
| Enforcer | Verifier | review migrations + invariants |
