# S16 — Docker & local/dev infra

> Status: **active** · Tier: **C**

## Mission

Own **portable local/dev runtime discipline**: reproducible stacks from declared
compose/scripts, no secrets baked into images, and one primary role per
container where containers are used.

## In scope

- Declared local bring-up (compose / svc scripts)
- Secrets via env/secret mounts — not image layers
- Single-responsibility containers when Docker is used

## Out of scope

- Production cloud topology → **S17**
- Product business logic → Academy domain subjects / context

## Employees

| Role | Employee | Enforce |
|------|----------|---------|
| Owner | Happy (ops) | services registry |
| Enforcer | Happy | boot/smoke |
