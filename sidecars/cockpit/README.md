# Cockpit — Mission Control

Portable kit face. FastAPI projects the target `.jarvis/` workroom.
Doctrine stays Markdown. **Task / AgentRun / Event / Approval** live in
`.jarvis/control.db` (SQLite, created on first serve). In portable mode,
TRACKER.md is generated from Tasks. In Codex/PCR mode, TRACKER.md is a guarded
legacy read-only archive and Tasks carry validated links to authoritative PCR
initiatives. React draws Mission Control (Command / Signal / Atelier by occasion).

```bash
<path-to-kit>/bin/cockpit open
# http://127.0.0.1:${COCKPIT_PORT:-3847}/
```

Do **not** put an HTTP `health:` URL on the cockpit service in `services.yml` —
compose uses TCP-only so the worker cannot deadlock on itself.

Check in a run:

```bash
curl -sS -X POST "http://127.0.0.1:${COCKPIT_PORT:-3847}/api/live/beat" \
  -H 'content-type: application/json' \
  -d '{"id":"jarvis","role":"assistant","mission":"cockpit slice","phase":"build","status":"running"}'
```

For Codex collaboration, record only lifecycle events the orchestrator actually
observed. Use the collaboration launch's unique identity as the run ID and keep
the fleet label stable:

```bash
<path-to-local-kit>/bin/codex-collab-event \
  --workroom <project>/.jarvis \
  --run-id '<observed-collaboration-id>' \
  --agent-id friday --role builder \
  --mission '<bounded mission>' --phase build --status running \
  --task-id T-12
```

Repeat only after an observed update; finish with the observed `done`, `failed`,
or `stopped` status. The helper writes the workroom store directly, so cockpit
HTTP may be down. It never reads Codex transcripts. Omit `--task-id` unless the
association is known.

## Source development without bouncing the stable board

Keep the installed service on its registered port. Run a separate reloadable
source backend and Vite HMR process:

```bash
COCKPIT_PORT=5680 <path-to-kit>/bin/cockpit dev <project>/.jarvis

cd <path-to-kit>/sidecars/cockpit/web
COCKPIT_PORT=5680 COCKPIT_WEB_PORT=5679 npm run dev
```

Open `http://127.0.0.1:5679`. Vite proxies both HTTP `/api/*` and WebSocket
`/api/stream` traffic to `127.0.0.1:5680`. The installed `svc` contract remains
the non-reloading `cockpit serve` command.
