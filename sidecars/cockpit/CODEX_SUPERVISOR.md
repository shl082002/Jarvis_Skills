# Codex App Server supervisor service

Mission Control API never owns or spawns Codex App Server. A separately registered
local service runs `bin/codex-supervisor`, binds only `127.0.0.1:5681`, and owns one
`codex app-server --stdio` child plus its JSON-RPC request-ID space.

## Environment contract

Required:

```text
JARVIS_WORKROOM=/absolute/path/to/project/.jarvis
```

Optional paths, both outside Git and owner-only:

```text
JARVIS_CODEX_SUPERVISOR_TOKEN_FILE=$JARVIS_WORKROOM/run/codex-supervisor.token
JARVIS_CODEX_SUPERVISOR_STATE_FILE=$JARVIS_WORKROOM/run/codex-supervisor-state.json
JARVIS_CODEX_SUPERVISOR_PYTHON=/absolute/path/to/cockpit/venv/bin/python
```

Mission Control API uses the same token-file path. The token is generated with
mode `0600`; it must never be passed in argv, committed, logged, written to
`control.db`, or returned to the browser.

Feature flags remain off by default:

```text
APP_SERVER_ENABLED=0
APP_SERVER_SHADOW=0
APP_SERVER_COMMANDS=0
```

`APP_SERVER_ENABLED=1` selects the loopback client and shallow health observation.
`APP_SERVER_COMMANDS=1` additionally permits start requests. Do not enable commands
until the registered service and a principal-approved authenticated mission pass
the live gate.

## Private HTTP contract

- `GET /health` — unauthenticated shallow process/protocol/queue status; no secrets.
- `POST /v1/missions/start` — bearer-token authenticated, idempotent, bounded queue.

There is no CORS response and no non-loopback bind option. The production port is
fixed at `5681`; startup refuses if another process owns it.

## Registry stanza example

This is documentation only. Runtime `.jarvis/services.yml` is owned by operations.

```yaml
codex-supervisor:
  role: local-provider-control
  port: 5681
  cwd: .jarvis/local-kit
  command: ./bin/codex-supervisor
  health: http://127.0.0.1:5681/health
  environment: local
  protected: true
  notes: Dedicated stdio owner; token path supplied through service environment.
```

Graceful `SIGTERM`/`SIGINT` stops HTTP intake, rejects queued work, terminates the
owned child, and releases the worker boundary. Logs contain method/path/status only; bodies and
authorization headers are never printed.
