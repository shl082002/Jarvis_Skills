# Note: Secrets & trust boundaries

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S08 — Security |
| **Covers** | SEC-001…004 |
| **Version** | 0.1.0 |

## What we extracted

**Secrets never live in git or logs.** API keys, tokens, passwords, and private
keys come from env/secret managers. Log redaction is part of the design.

**Don’t build queries/commands from concatenated untrusted strings.** Use
parameterized queries / safe APIs. Shell out only with argument arrays, not
interpolated scripts.

**Least privilege.** Tokens and roles get the minimum scopes needed. Shared
god-tokens in client bundles are a defect.

**Trust boundaries.** Anything crossing from client, webhook, or file input is
untrusted: validate shape/auth, encode for the sink (HTML/SQL/shell).

## Mental model

Assume the client is hostile. Assume logs are public someday.

## Do

- `.env` + secret manager; never commit secrets
- Parameterized SQL / ORM binds
- Server-side authz checks (pairs with API-005)

## Don't

- `Authorization` headers printed in debug logs
- `query = "SELECT * FROM u WHERE id=" + userInput`
- Long-lived admin keys in frontend env `VITE_*` / `NEXT_PUBLIC_*`

## Citations (receipts only)

| Ref | Why | URL |
|-----|-----|-----|
| OWASP Top 10 | Baseline | https://owasp.org/www-project-top-ten/ |
| API-005 | Server validates | academy S05 |
