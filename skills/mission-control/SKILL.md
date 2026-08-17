---
name: mission-control
description: Living board + house lights — wake/sleep including the board, Deploy is a dispatch, TCP-only health. Use for lights on/off, Mission Control, cockpit, HAPPY turn-on/turn-off, or when tempted to Down the board from its own face.
---

# Mission Control — the living board and the lights

The workroom has a face (cockpit on loopback) and a butler (`bin/svc` + HAPPY).
They are not the same lever.

## Lights

Principal “turn on” / “turn off” / “lights on” / “lights off” means the
**whole registry**, including AI_Con's local **Mission Control** API/UI. The
installed portable cockpit remains unregistered and opt-in.

| Ask | Muscle |
|-----|--------|
| Lights on | `bin/svc lights on` (or `svc up all`) |
| Lights off | `bin/svc lights off` (or `svc down all`) |
| Board only | `svc up ai-con-cockpit-api` then `svc up ai-con-cockpit-ui` |
| Board sleep | `svc down ai-con-cockpit-ui` then `svc down ai-con-cockpit-api` |

HAPPY must not skip the board on a house sleep. Status before action
(`svc status`). Bind 127.0.0.1 only.

Every house wake restarts both local Mission Control entries, even if healthy,
so the board starts from the current local-kit code. Preserve other healthy
services; ordinary source iteration still uses UI HMR and backend reload.

## Face vs butler

- The **face** mutates workroom state (mode, tasks, Deploy/Stop/Explain).
- The face **must not Down itself** — that suicides the page. Cockpit Down
  from the UI is refused on purpose.
- **HAPPY / svc** stops the board. That is the legal off switch.

## Gauntlet switch

The header **Gauntlet Off / On** is the principal's declare. It writes
`.jarvis/run/GAUNTLET_ACTIVE` — same file as `gauntlet open` / `close`.
The assistant never flips it. Off is the default.

## Health (T-10 class)

Never HTTP-health the board from the same worker that serves it (deadlock).
Registry: **TCP-only** for the cockpit API. The separate Vite UI may use an HTTP
health URL. Never HTTP-health the API entry from its own worker.

## Deploy is a dispatch

When the principal or the board **Deploys** a named fleet agent, the assistant
**launches that agent** with a mission brief, then commands (spot-check,
records, brief the principal). The assistant does not wear the hat and type
the slice. See `agents/friday.md` / `skills/council/` and charter amendment
on Deploy.

Discuss/plan mode still **blocks FRIDAY** until build.

## Codex/PCR compatibility

When `.jarvis/control-plane.json` selects `codex-pcr`, Mission Control Tasks are
the live queue and `PCR_DOCS` is the durable authority. `TRACKER.md` is legacy
read-only: no import, export, restart, or Task write may change it. Seed current
initiatives explicitly with a validated `pcr_path`; never bulk-import history.

## AI_Con local-first boundary

The installed portable-kit cockpit is opt-in. Do not register, start, health,
open, or use it unless Mr. Stark explicitly asks for the kit cockpit. Ordinary
AI_Con cockpit improvement uses `.jarvis/local-kit` and separately named local
development services; it never mutates `.jarvis/kit` or portable `Jarvis_Skills`.

## Observed Codex lifecycle

When the AI_Con local cockpit is active, project real fleet state through:

```text
.jarvis/local-kit/bin/codex-collab-event --workroom .jarvis \
  --run-id <unique-cycle-id> --agent-id <fleet-role> --role <role> \
  --mission <mission> --phase <phase> --status <running|done|failed|stopped> \
  [--task-id T-N]
```

- Emit `running` only after a collaboration launch succeeds.
- Refresh `running` only after an observed mailbox/status update.
- Emit the actual terminal state after completion, failure, or interruption.
- Use one collision-safe run ID per collaboration cycle; never reuse the fleet
  role as the run primary key.
- Never scrape Codex transcripts or invent process telemetry. If observation
  stops, allow the run to become stale/unknown.
- HAPPY's manual beat remains a fallback, not the normal Codex path.

## After lights on

Confirm with `svc status` (observed, not assumed). Offer the loopback URL.
Do not claim the UI is current without a live check.
