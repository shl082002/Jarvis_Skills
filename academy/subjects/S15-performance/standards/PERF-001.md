# PERF-001 — Measure before optimizing

> Law card only. Teaching content: `notes/measure-bounds-timeouts.md`

| Field | Value |
|-------|-------|
| **Subject** | S15 |
| **Status** | `approved` |
| **Severity** | `minor` |
| **Enforcement** | Builder + Verifier |
| **Notes** | `notes/measure-bounds-timeouts.md` |
| **Version** | 1.0.0 |

## Principle

Performance changes cite a measured bottleneck or explicit risk; they are not speculative rewrites.

## Why

Unmeasured optimization burns time and often hurts clarity.

## Pass / fail

| Pass | Fail |
|------|------|
| Metric or repro attached to the change | Rewrite hot path on vibes |

## Exceptions

- Explicitly measured / principal-approved deviations with a revisit date

## Citations

| Ref | Type | URL |
|-----|------|-----|
| Subject notes | internal | `notes/measure-bounds-timeouts.md` |

## Related

- Notes: `notes/measure-bounds-timeouts.md`
