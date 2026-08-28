# Jarvis Engineering Academy

Portable **engineering company law** for any install.  
**Zero project domain knowledge.**

## Three artifacts (do not cluster)

| Artifact | Where | Holds |
|----------|-------|-------|
| **Standard** | `subjects/<slug>/standards/<ID>.md` | Lean **law card** |
| **Note** | `subjects/<slug>/notes/*.md` | **Extracted curriculum** |
| **Sources** | `subjects/<slug>/SOURCES.md` | Bibliography only |

**Catalog:** [CATALOG.md](./CATALOG.md) · **Registry:** [registry.yaml](./registry.yaml) (ID → path)

Law cards are **subject-owned** so the tree scales. Do not dump all IDs in one folder.

```text
academy/
├── README.md
├── CATALOG.md
├── registry.yaml
├── templates/
├── packs/              # employee how-to (scaffold)
├── evals/              # prove packs/employees (scaffold)
├── exams/              # Phase 3 examination engine — rubrics + verdict contract
├── scout/              # research → candidate → board
└── subjects/
    └── S10-css-responsive-layout/
        ├── SUBJECT.md
        ├── STANDARD-SLOTS.md
        ├── notes/…             teaching
        └── standards/          law cards for this subject only
            ├── CSS-RESP-001.md
            └── …
```

## Layers vs the rest of the kit

| Layer | Where | Question |
|-------|-------|----------|
| Policy | charter, process skills | How do we work? |
| Judgment | `assets/learning/` | Why does this force exist? |
| Academy standard | `subjects/…/standards/` | What must be true? |
| Academy note | `subjects/…/notes/` | How do we teach it? |
| Packs / evals | `packs/`, `evals/` | How do employees practice / prove it? |
| Project context | `WORKROOM/context/` | What is *this* product? |

## Status (v1.0.0) — faculty complete

| | |
|--|--|
| Active subjects | **S01–S18** (no stubs) |
| Topic notes | 21 |
| Law cards | **74 approved** |
| Packs / evals | Scaffold (templates ready) |
| Scout | Procedure ready — never auto-approves |

## Invoke

`skills/academy/` · `commands/academy.md` · domain → `skills/project-context/`
