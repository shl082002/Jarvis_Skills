# Evaluations

Prove an employee (or skill pack) against **approved standards** before bumping
a version claim. Evals are evidence, not vibes.

## Layout

```text
evals/
├── README.md
├── TEMPLATE.md
└── <subject-or-employee>/
    └── <eval-slug>.md
```

## Rules

1. Cite the standard IDs under test.
2. Pass/fail criteria must be observable (diff, log, test output, LIVE step).
3. A green unit suite alone does not mint LIVE-VERIFIED (`skills/verify-live/`).
4. Board (principal + Architect) owns “employee version bump” calls.

## Status

Scaffold only in v1.0.0 — write evals when a pack or employee claim needs proof.
