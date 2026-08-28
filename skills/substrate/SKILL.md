# Substrate — Phase 2 control plane

**Scope:** `control.db` queue · `brain.db` recall · janitor tick · MCP facade v0.

## Write authority

- **Tasks / Runs / Events / Approvals / Dispatches / Work orders** → `.jarvis/control.db`
- **Knowledge index** → `.jarvis/brain.db` (separate file — CB-3)
- **TRACKER.md** → projection; `tracker_is_stale()` when Markdown edited without export

## CLI

| Command | Purpose |
|---------|---------|
| `bin/control get-next-work [--kind exam]` | Atomic claim next queued work order |
| `bin/control dispatch list\|consume` | Dispatch queue (replaces dispatch.json race) |
| `bin/control push-grant open\|consume` | Approvals table + PUSH_GRANT file |
| `bin/recall "<query>"` | FTS over workroom + kit + chronicle |
| `bin/janitor [--reindex-brain]` | Reap leases, export tracker, optional reindex |

## MCP

Register `.mcp.json` in each harness. Tools: `recall`, `get_next_work`, `get_state`.

HTTP parity on cockpit: `GET /api/recall`, `GET /api/work-orders/next`, `POST /api/janitor/tick`.

## Exam wire

`bin/exam promote|run` mirrors JSON work-orders into `control.db` via `academy/exams/lib/work_order_sync.py`.

## Tests

```bash
tests/test-p2-substrate.sh
```
