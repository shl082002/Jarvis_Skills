# Note: Local stack hygiene

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S16 — Docker & local/dev infra |
| **Covers** | DOCK-001…003 |
| **Version** | 0.1.0 |

## What we extracted

**Local bring-up is declared.** Compose files, svc registry entries, or scripts
must recreate the stack — tribal “run these five terminals” is not enough.

**Secrets are mounts/env, never layers.** Baking keys into images leaks forever.

**One primary role per container.** Sidecar patterns are fine; kitchen-sink
containers that are app+db+redis in one process image are not.

## Mental model

If a new machine cannot boot the stack from docs+files, the stack is folklore.

## Do

- Register services in the project service map
- Pass secrets at runtime
- Split database and app containers

## Don't

- `ENV AWS_SECRET=` in Dockerfile
- Undocumented manual port rituals as the only path
- One container that is the entire company

## Citations (receipts only)

| Ref | Why | URL |
|-----|-----|-----|
| SEC-001 | No secrets in source | academy S08 |
