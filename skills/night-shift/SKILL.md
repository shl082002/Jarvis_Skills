# Night Shift — Phase 4a Janitor + 4b Dreaming

**Tier (a):** reap, alert, consolidate — **never executes work.**  
**Tier (b):** enqueue + claim + run **`kind=exam` only** — sandbox path via `bin/exam`.

## Janitor (4a)

```bash
bin/janitor tick [--reindex-brain]   # one pass
bin/janitor status                   # JANITOR.json
bin/janitor arm [--interval 30]      # launchd StartInterval (macOS)
bin/janitor disarm
```

**Off until armed** (deploy ≠ enable). Telegram alerts stored Off (P4-2).

### Tier (a) invariant

`tick()` must leave `promoted`/`claimed` empty and must not create new `running` work orders. Expired leases → `queued` only.

## Dreaming (4b)

```bash
bin/dream tick [--force]             # night window OR --force for lab
bin/dream status
bin/dream arm [--interval 300]       # launchd — Off until armed
bin/dream disarm
```

Queue: `.jarvis/dream-queue.json` (seed from `adapters/dream-queue.example.json` on install).

Caps (`.jarvis/run/DREAM.json`): `max_enqueue_per_night`, `max_concurrent`, `night_start_hour`, `night_end_hour`.

### Tier (b) rules

- **`kind=exam` only** — no client, internal, or incident work
- Claim holder: `dreamer`
- Execution: `bin/exam run` on sandbox — no push, no deploy, no headless Claude (that's 4d)

## Morning digest (4c)

```bash
bin/digest write [workroom]   # → .jarvis/inbox/morning.md
bin/digest json [workroom]
```

`bin/morning-open` uses digest when kit API is present (ruling queue + night report + services).

## Rulings

See `.jarvis/chronicle/2026-08-29/phase4-lean-ruled.md`. **4d dispatcher** and **4e certificate rule** deferred — lean close is 4a+4b+4c.
