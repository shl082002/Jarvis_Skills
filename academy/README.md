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
| Project context | `WORKROOM/context/` | What is *this* product? |

## Status (v0.5.0)

| | |
|--|--|
| Active subjects | S01–S06, S08–S12 (Tier A core + frontend) |
| Stub subjects | S07, S13–S18 |
| Topic notes | 14 |
| Law cards | **49 approved** |

## Invoke

`skills/academy/` · `commands/academy.md` · domain → `skills/project-context/`
