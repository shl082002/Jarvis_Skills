# S15 — Performance

> Status: **active** · Tier: **C**

## Mission

Own **portable performance discipline**: measure before optimizing, bound
unbounded work (pagination / limits), and put timeouts on external calls.
Vendor profilers are tools, not law.

## In scope

- Evidence before micro-optimization
- Pagination / limits for list and query surfaces
- Timeouts and cancellation on outbound I/O

## Out of scope

- Premature caching architectures without evidence
- CDN product choice → STACK
- UX perceived performance polish → **S12** (with honesty)

## Employees

| Role | Employee | Enforce |
|------|----------|---------|
| Owner | Builder | implements |
| Enforcer | Verifier | review + load smoke when asked |
