# Employee skill packs

How-to packs bound to **approved standard IDs**.  
Standards are law; packs teach the hands.

## Layout

```text
packs/
├── README.md
├── TEMPLATE.md
└── <employee>/
    └── <pack-slug>.md    # binds to one or more standard IDs
```

## Rules

1. Every pack lists `standards: [ID, …]` — only **approved** IDs.
2. Packs do not invent new law; they operationalize existing cards.
3. Exercises stay small and checkable (later: `evals/`).
4. Domain/product how-tos stay in `WORKROOM/context/`, not here.

## Status

Scaffold only in v1.0.0 — author packs as employees need them.
