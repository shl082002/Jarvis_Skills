# Night Shift — Phase 4a Janitor

**Tier (a):** reap, alert, consolidate — **never executes work.**

## CLI

```bash
bin/janitor tick [--reindex-brain]   # one pass
bin/janitor status                   # JANITOR.json
bin/janitor arm [--interval 30]      # launchd StartInterval (macOS)
bin/janitor disarm
```

**Off until armed** (deploy ≠ enable). Telegram alerts stored Off (P4-2).

## Invariant

`tick()` must leave `promoted`/`claimed` empty and must not create new `running` work orders. Expired leases → `queued` only.

## Rulings

See `.jarvis/chronicle/2026-08-29/phase4-lean-ruled.md`.
