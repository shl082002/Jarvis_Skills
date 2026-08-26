# S07 — Error handling & observability

> Status: **active** · Tier: **A**

## Mission

Own **portable failure discipline**: typed/structured errors, no silent swallows,
request-scoped logs, and detectable critical-path failures. Product-specific
alerting stacks are convention; this subject is engineering hygiene.

## In scope

- Structured errors (code + message) at boundaries
- Log or propagate — never swallow
- Correlation / request context on logs
- Critical failures must be detectable

## Out of scope

- Vendor APM choice → convention / STACK
- Full SRE runbooks → project ops
- Security logging of secrets → **S08**

## Employees

| Role | Employee | Enforce |
|------|----------|---------|
| Owner | Builder | implements |
| Enforcer | Verifier | review + LIVE failure paths |
