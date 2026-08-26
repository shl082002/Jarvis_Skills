# S09 — React & frontend architecture

> Status: **active** · Tier: **B**  
> Registry: `academy/registry.yaml` → `S09`

## Mission

Own **portable frontend architecture law**: how UI state is classified, where
truth lives, how components compose, and how the client relates to the server.
Stack choices (Next vs Vite, TanStack vs SWR) belong in project conventions —
principles here do not name a vendor as mandatory.

## In scope

- Server state vs client/UI state
- Single source of truth per piece of state (React “Thinking in React”)
- Lifting state / composition over duplication
- UI as projection of domain data — not a second business rules engine
- Explicit ownership of data fetching (library or module — not ad-hoc scatter)

## Out of scope

- CSS / layout → **S10**
- Accessibility mechanics → **S11**
- Product feel / copy → **S12**
- “Use library X” → `WORKROOM/context/CONVENTIONS.md`

## Employees

| Role | Employee | Must know | Must enforce |
|------|----------|-----------|--------------|
| Owner | Builder | React mental model | implementation |
| Designer | Designer | composition boundaries | design handoff |
| Enforcer | Verifier | architecture review | slice gates |

## Verification layers

- [x] Code review — classify each piece of state
- [x] Grep/architecture — business invariants not only in UI
- [ ] LLM review — structure judgment only

## Standards

See [STANDARD-SLOTS.md](./STANDARD-SLOTS.md).
