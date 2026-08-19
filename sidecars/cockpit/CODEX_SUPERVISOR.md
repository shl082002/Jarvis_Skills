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
JARVIS_CODEX_SUPERVISOR_EVENT_FILE=$JARVIS_WORKROOM/run/codex-supervisor-events.json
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
- `GET /v1/interactions?after=<cursor>` — bearer-token authenticated, bounded feed
  of normalized question/approval requests and observed resolution notifications.
- `POST /v1/interactions/respond` — bearer-token authenticated, typed and idempotent
  JSON-RPC response delivery. A successful transport write is not reported as an
  observed provider acknowledgement.
- `POST /v1/missions/interrupt` — idempotent interrupt intent; transport success
  remains unconfirmed until an interrupted `turn/completed` event is observed.
- `POST /v1/missions/continue` — resumes the materialized bound thread, then starts
  a new turn while retaining previous/current turn continuity.

Questions and approvals remain disjoint. Question responses use the pinned
`ToolRequestUserInputResponse` answers-map shape. Approvals accept only the V1
one-shot `accept` or `decline` decision; session-wide and policy-amendment grants
are intentionally outside this slice. Provider requests are persisted before the
Board projects `Needs You`, and only `serverRequest/resolved` closes a non-fake
delivery as resolved.

There is no CORS response and no non-loopback bind option. The production port is
fixed at `5681`; startup refuses if another process owns it. The bounded event feed
is persisted owner-only so API polling can resume by cursor after a daemon restart.
Graceful shutdown closes the HTTP socket before process exit and permits immediate
same-port supervisor rebinding without allowing a second active owner.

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
