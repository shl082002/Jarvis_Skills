# S17 — Cloud deployment (AWS-shaped)

> Status: **active** · Tier: **C**

## Mission

Own **portable cloud-ops hygiene** for AWS-shaped (or equivalent) deploys:
declared infrastructure/config, no long-lived cloud credentials in repos, and
least-privilege IAM. Exact account topology is project STACK.

## In scope

- Infra/config as declared code or templates
- No cloud credentials committed
- Least privilege for roles/policies used by the app

## Out of scope

- Choosing AWS vs GCP vs other → STACK / principal
- Full Well-Architected review → project engagement
- Local Docker only → **S16**

## Employees

| Role | Employee | Enforce |
|------|----------|---------|
| Owner | Happy | deploy paths |
| Enforcer | Happy | credential / IAM review |
