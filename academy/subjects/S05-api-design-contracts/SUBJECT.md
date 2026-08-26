# S05 — API design & contracts

> Status: **active** · Tier: **A**  
> Registry: `academy/registry.yaml` → `S05`

## Mission

Own **portable API surface law**: how mutations and reads are shaped, how errors
look, what gateways may do, and how push relates to request/response. No product
domain rules.

## In scope

- Request/response as mutation path; push as broadcast (WS-001)
- Consistent error envelope
- Server-side validation
- Gateway as edge, not domain brain
- Version stability of public shapes

## Out of scope

- Concrete stack (FastAPI vs Express) → project `context/STACK.md`
- Domain endpoints and resource names → project Product Truth
- Frontend clients → **S09**

## Employees

| Role | Employee | Must know | Must enforce |
|------|----------|-----------|--------------|
| Owner | Architect | API map | design reviews |
| Builder | FRIDAY | handlers, schemas | implementation |
| Enforcer | EDITH | contract + live checks | slice gates |

## Verification layers

- [x] Contract / schema tests
- [x] Live mutate + observe push when realtime is in scope
- [x] Architecture check — no domain logic in gateway

## Standards

See [STANDARD-SLOTS.md](./STANDARD-SLOTS.md).

## Scout readiness

`SOURCES.md` reserved — official HTTP/API docs only when Phase 2 opens.
