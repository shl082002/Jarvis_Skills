# S01 — Code quality

> Status: **active** · Tier: **A**  
> Registry: `academy/registry.yaml` → `S01`

## Mission

Own **baseline engineering hygiene**: clarity, structure, fail-fast validation,
honest naming, and minimal diffs. This subject is universal — it does not encode
any product domain.

## In scope

- Readable, single-purpose functions and modules
- Early validation / guard clauses
- Naming that matches behavior
- No silent error swallowing
- Prefer composition; avoid unnecessary abstraction
- Diff discipline (touch only what the slice needs)

## Out of scope

- Language-specific type rules → **S04** (TypeScript)
- Test strategy → **S06**
- Security → **S08**
- Project conventions (formatter, import order) → `WORKROOM/context/CONVENTIONS.md`

## Employees

| Role | Employee | Must know | Must enforce |
|------|----------|-----------|--------------|
| Owner | Builder | style of surrounding code | implementation |
| Enforcer | Verifier | review + lint gates | slice checks |

## Verification layers

- [x] Linter / formatter where the project enables them
- [x] Code review against CQ standards
- [ ] LLM review — only for judgment calls (naming, structure)

## First standard candidates

See [STANDARD-SLOTS.md](./STANDARD-SLOTS.md).

## Scout readiness

`SOURCES.md` reserved. Prefer language-agnostic engineering sources when Phase 2 opens.
