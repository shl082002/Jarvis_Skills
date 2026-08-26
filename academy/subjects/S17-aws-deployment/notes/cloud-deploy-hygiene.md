# Note: Cloud deploy hygiene

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S17 — Cloud deployment (AWS-shaped) |
| **Covers** | AWS-001…003 |
| **Version** | 0.1.0 |

## What we extracted

**Declare the infrastructure.** Click-ops without a recoverable declaration is
a future incident. IaC / templates / checked-in config — pick one and keep it
true.

**No long-lived cloud keys in git.** Use OIDC, instance roles, or short-lived
creds. Committed access keys are a pager event waiting to happen.

**Least privilege.** App roles get the actions and resources they need — not
`*` on `*`.

## Mental model

Cloud access is production power. Treat it like production money.

## Do

- Check in Terraform/CDK/CloudFormation/Pulumi (or equivalent) for real envs
- Prefer role assumption over static keys
- Scope IAM to resource ARNs and actions used

## Don't

- Commit `AKIA…` keys
- AdminAccess on the app runtime role “for convenience”
- Undocumented console-only prod that nobody can rebuild

## Citations (receipts only)

| Ref | Why | URL |
|-----|-----|-----|
| SEC-001 / SEC-003 | Secrets + least privilege | academy S08 |
| GIT deploy≠enable | Flags | academy S03 |
