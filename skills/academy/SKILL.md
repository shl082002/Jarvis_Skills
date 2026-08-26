---
name: academy
description: Engineering Academy — subject-owned lean standards, notes for teaching, citations as receipts. Use when citing company law by ID (via registry), teaching from notes, or drafting standards. Domain law → project-context.
---

# Engineering Academy

## Artifacts

| Open this… | When… |
|------------|--------|
| `CATALOG.md` | Find subject → note → standard |
| `registry.yaml` | Resolve **ID → path** |
| `subjects/…/standards/<ID>.md` | Enforce / cite law |
| `subjects/…/notes/*.md` | Teach / learn |
| `subjects/…/SOURCES.md` | Bibliography |
| `packs/` | Employee how-to bound to IDs |
| `evals/` | Prove a pack / employee claim |
| `scout/` | Research → candidate (board approves) |
| `WORKROOM/context/` | Product-specific truth |

**Never** add law cards outside `subjects/<slug>/standards/`.  
**Never** tell an agent “go read this external book” as the lesson.
**Never** auto-approve scout output.

## Resolve root

1. `.jarvis/kit/academy/`
2. Kit checkout `academy/`
3. `POLICY.md` → `academy:` override

## Workflow

1. **Navigate** → `CATALOG.md` or `registry.yaml` by ID.
2. **Cite law** → open the path from the registry.
3. **Teach** → linked `notes/` file beside that subject.
4. **New law** → `subjects/<slug>/standards/<ID>.md` + note + registry + catalog.
5. **Domain law** → `project-context`.

## Enforcement

Approved IDs are company law. Review walks `skills/review/references/academy-gate.md`.
Builders (FRIDAY) and verifiers (EDITH / verify-live) cite IDs when Academy is installed.
