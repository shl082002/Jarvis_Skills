# DOCK-002 — Secrets not baked into images

> Law card only. Teaching content: `notes/local-stack-hygiene.md`

| Field | Value |
|-------|-------|
| **Subject** | S16 |
| **Status** | `approved` |
| **Severity** | `blocker` |
| **Enforcement** | Happy + Verifier |
| **Notes** | `notes/local-stack-hygiene.md` |
| **Version** | 1.0.0 |

## Principle

Images and Dockerfiles do not embed secrets; runtime env or secret mounts supply them.

## Why

Image layers retain secrets permanently.

## Pass / fail

| Pass | Fail |
|------|------|
| Secrets via env/mount | ENV with live credentials in Dockerfile |

## Exceptions

- Explicitly measured / principal-approved deviations with a revisit date

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Subject notes | internal | `notes/local-stack-hygiene.md` |

## Related

- Notes: `notes/local-stack-hygiene.md`
