# Adapter — Codex with PCR continuity

Codex workspaces may already own a project fleet under `.codex/agents/` and
durable initiative records under `PCR_DOCS/`. The adapter merges around those
surfaces; it never replaces them.

## Install

```bash
JARVIS_COCKPIT_PORT=5678 \
  /path/to/Jarvis_Skills/adapters/install.sh codex /path/to/project
```

The example is AI_Con's port. Other projects may choose another; omission uses
the portable `3847` default. The value must be a decimal integer from 1 to
65535.

The installer:

- stages the portable kit under `.jarvis/kit/`;
- adds only missing Codex-compatible operational skills to `.agents/skills/`;
- leaves `.codex/config.toml`, `.codex/agents/`, existing skills, and `JARVIS.md`
  untouched;
- writes `.jarvis/control-plane.json`, naming `PCR_DOCS` as durable authority;
- freezes any existing `.jarvis/TRACKER.md` as a legacy read-only archive;
- appends one TCP-only `cockpit` entry without rewriting existing registry
  entries or comments;
- excludes machine-local dependency and cache trees while preserving tracked
  runtime assets such as `sidecars/cockpit/web/dist`.

The installer refuses an existing control-plane policy that would permit
tracker writes. This turns a policy mismatch into a visible failure instead of
silently making the archive writable.
An existing cockpit stanza must have both the requested executable
`env COCKPIT_PORT=<project-port>` command and matching `port`; mismatches fail
before the installer writes any target file.

Legacy tracker/handover/boot/day-close skills remain available inside the
portable `.jarvis/kit` stage but are not projected into Codex discovery. This
prevents them from competing with the workspace's PCR continuity rules.

## Task/PCR contract

Mission Control Tasks live in `.jarvis/control.db`. A task may carry `pcr_path`,
which is validated to remain below the configured PCR root and to point to a PCR
initiative directory. The task is the live queue; the linked `PLANNING.md`,
`PROGRESS.md`, and `COMPLETION.md` remain the durable record.

Seed current initiatives explicitly through `POST /api/tasks`:

```json
{
  "title": "Encryption hardening",
  "lane": "now",
  "status": "running",
  "owner": "friday",
  "next_action": "Implement W0 rotation foundation",
  "pcr_path": "2026-08-17_pcr_docs/encryption_hardening"
}
```

There is deliberately no bulk scan of PCR directories and no tracker import.
Explicit seeding prevents completed or parked history from reappearing as live
work.

## Rollback

Stop `cockpit`, remove its appended registry stanza, remove only kit-owned
`.jarvis/kit/`, `.jarvis/bin/*` files, and newly added skill directories, then
remove `.jarvis/control-plane.json` and `.jarvis/control.db` if Mission Control
state is no longer wanted. Never delete or rewrite `TRACKER.md`, `PCR_DOCS/`,
`.codex/`, or pre-existing `.agents/skills/` entries.
