---
description: Project the workroom glance — chat first; offer the localhost board. Never a second tracker.
---

Apply `skills/heimdall/SKILL.md`.

1. Text glance from `HANDOVER.md`, `TRACKER.md`, `LEDGER.md`, `live/`
   (missing heartbeat = unknown).
2. If they asked for the board: `bin/cockpit open` (or `heimdall open`) —
   use the loopback `cockpit` port in `.jarvis/services.yml`. Do not bind
   0.0.0.0.
3. Refresh state with `bin/heimdall project` before claiming the UI is current.
