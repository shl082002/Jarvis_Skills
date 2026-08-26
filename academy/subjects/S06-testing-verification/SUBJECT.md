# S06 — Testing & verification

> Status: **active** · Tier: **A**

## Mission

Own **portable test discipline**: tests prove behavior, stay deterministic, and
cover critical paths. Framework choice (Jest/Vitest/pytest) is convention.
Live verification remains `verify-live` / EDITH — this subject is automated proof.

## In scope

- Behavior-focused tests
- Determinism / flake control
- Critical-path coverage expectations
- Clear failure messages

## Out of scope

- Evidence ladder / LIVE-VERIFIED → `skills/verify-live/`
- Coverage % quotas as vanity → conventions if any

## Employees

| Role | Employee | Enforce |
|------|----------|---------|
| Owner | Verifier | gates |
| Builder | Builder | writes tests with code |
