# S08 — Security (application & secrets)

> Status: **active** · Tier: **A**

## Mission

Own **portable application security hygiene**: secrets handling, injection-safe
data access, least privilege, and trust-boundary validation. Cloud IAM depth is
**S17**; this subject is code-and-config everyday law.

## In scope

- Secrets not in source/logs
- Parameterized queries / safe command construction
- Least privilege for tokens and roles in app config
- Validate/encode at trust boundaries

## Out of scope

- Full threat models / pen tests → project process
- AWS account structure → **S17**

## Employees

| Role | Employee | Enforce |
|------|----------|---------|
| Owner | Architect | design |
| Enforcer | Verifier | review + scanners when present |
