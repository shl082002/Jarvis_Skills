# S03 — Git & change discipline

> Status: **active** · Tier: **A**  
> Registry: `academy/registry.yaml` → `S03`

## Mission

Own **how change enters the repository**: slice-sized branches, revertible history,
honest ledger of working branches, and the push ceiling. Git discipline is how we
keep velocity without losing the ability to undo.

## In scope

- One slice = one branch = one shippable unit
- Stacked branches and merge order (ledger as map)
- Worktree isolation for builds
- Push ceiling (feature branch only; principal gate)
- Atomic commits (what + why)
- Deploy ≠ enable (flags)

## Out of scope (explicit)

- GitHub UI preferences → convention
- Code review taste → **S04** / review skill
- CI pipeline YAML → **S16** / **S17**

## Employees

| Role | Employee | Must know | Must enforce |
|------|----------|-----------|--------------|
| Owner | Git Manager | branch law, push ceiling | PR/branch ops |
| Commander | Jarvis | ledger updates, stack order | dispatch |
| Enforcer | Git Manager + Verifier | no mainline push from agents | harness + review |

## Verification layers

- [x] Policy — charter law 3, 17; build-discipline skill
- [x] Harness — deny mainline push / force-push where encoded
- [x] Ledger audit — U/librarian drift checks
- [ ] Automated — branch protection on remote (project convention)

## First standard candidates

See [STANDARD-SLOTS.md](./STANDARD-SLOTS.md). Five candidates from charter + build-discipline.

## Scout readiness

Low priority for web scout — internal kit law is authoritative. Phase 2 may add
evidence links to git best-practice specs only where useful.
