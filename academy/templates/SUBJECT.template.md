# Subject brief — {{ID}} {{TITLE}}

> Status: `stub` | `active` | `complete`  
> Tier: {{A|B|C}}  
> Registry: `academy/registry.yaml` · Catalog: `academy/CATALOG.md`

## Mission

What engineering problems does this subject own?

## In scope

-

## Out of scope

- Project **conventions** → `WORKROOM/context/CONVENTIONS.md`
- Process **policies** → charter / process skills
- Teaching essays → **`notes/`** (not standards)

## Employees

| Role | Employee | Must know | Must enforce |
|------|----------|-----------|--------------|
| Owner | | | |
| Enforcer | | | |

## Layout (required when active)

```text
SUBJECT.md
OWNERS.md
STANDARD-SLOTS.md   ← links each ID → note
SOURCES.md          ← bibliography only
LINKS.md
notes/
  <topic>.md        ← extracted curriculum
standards/
  <ID>.md           ← lean law cards (subject-owned)
```

## Verification layers

- [ ] Static / lint
- [ ] Automated test
- [ ] Architecture check
- [ ] LLM review (judgment only)

## Scout readiness

Fill `SOURCES.md` allowlist before Phase-2 research. Extract findings into **notes**, then mint lean **standards** under **this** subject’s `standards/` folder (never the top-level dump).
