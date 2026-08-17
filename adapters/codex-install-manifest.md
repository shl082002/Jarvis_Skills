# Codex/PCR install and rollback manifest

## Preflight

1. Stop Mission Control if it is already running; leave product services alone.
2. Hash `JARVIS.md`, `.jarvis/TRACKER.md`, `.jarvis/services.yml`, `.codex/`,
   `.agents/skills/`, and the selected `PCR_DOCS` initiatives.
3. Run the disposable rehearsal with the exact current PCR paths and require
   every check to pass.
4. Confirm port `5678` is available for AI_Con and no existing `cockpit` stanza
   disagrees with the coupled command/port contract.

## Real install command

```bash
JARVIS_COCKPIT_PORT=5678 \
  /path/to/Jarvis_Skills/adapters/install.sh codex /path/to/project
```

Expected mutations:

- refresh `.jarvis/bin/{svc,gauntlet,heimdall,cockpit,voice-inbox,voice-say,browse-env,morning-open}`
  when the corresponding kit executable exists;
- replace the kit-owned stage
  `.jarvis/kit/{agents,commands,skills,assets,sidecars,bin}`;
- exclude `.venv`, `venv`, `node_modules`, `__pycache__`, `*.pyc`, `*.pyo`,
  `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.cache`, `.tox`, `.nox`,
  `.vite`, `.parcel-cache`, and `.turbo`, while preserving tracked
  `sidecars/cockpit/web/dist` byte-for-byte;
- create `.jarvis/control-plane.json` with Codex/PCR safety policy if absent;
- append one `cockpit` service stanza to `.jarvis/services.yml` if absent, with
  executable `cmd: env COCKPIT_PORT=5678 .jarvis/bin/cockpit serve .jarvis` and
  `port: 5678`;
- add only missing Codex-compatible skill directories below `.agents/skills/`:
  `browse`, `ideate`, `investigate`, `judgment-library`, `mission-control`, `qa`,
  `review`, `services`, and `verify-live`;
- leave `JARVIS.md`, `.jarvis/TRACKER.md`, `.codex/`, existing skills, and
  `PCR_DOCS/` byte-identical;
- create `.jarvis/control.db` only when Mission Control first accesses Tasks.

Seed each current initiative explicitly with `POST /api/tasks` and a validated
PCR-root-relative `pcr_path`. Do not scan or import historical tracker/PCR data.
Every reinstall must pass the same `JARVIS_COCKPIT_PORT=5678`; a different port
or an uncoupled existing command is refused before target mutation.

## Rollback

1. Stop `cockpit` through HAPPY/`svc`; do not use the cockpit UI to stop itself.
2. Restore `.jarvis/services.yml` from the preflight copy, or remove only the
   appended `cockpit` stanza.
3. Remove the exact newly added `.agents/skills/<name>` directories listed by
   the install log; never remove pre-existing PCR council skills.
4. Restore the preflight `.jarvis/kit/` stage and each pre-existing executable
   in `.jarvis/bin/`. Remove a staged directory or executable only when the
   preflight manifest proves it did not exist before installation.
5. Preserve `.jarvis/control.db` as rollback evidence, or archive it before
   removal. Remove `.jarvis/control-plane.json` only if Mission Control is fully
   rolled back.
6. Re-hash the protected files. `TRACKER.md`, `PCR_DOCS/`, `JARVIS.md`,
   `.codex/`, and pre-existing skills must match the preflight hashes.

The rollback never rewrites, imports, exports, deletes, or changes permissions
on the legacy tracker.
