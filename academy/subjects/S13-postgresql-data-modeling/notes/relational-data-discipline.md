# Note: Relational data discipline

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S13 — PostgreSQL & data modeling |
| **Covers** | DATA-001…004 |
| **Version** | 0.1.0 |

## What we extracted

**Schema change is versioned.** Hand-edited prod schemas and undocumented drifts
are defects. Migrations (or equivalent declared history) are the record.

**Real invariants belong in the database**, not only in application hope.
Uniqueness, foreign keys, and check constraints catch races the app misses.

**Multi-statement invariants need transactions.** Partial commits leave corrupt
states that no retry can safely invent away.

**Indexes follow access patterns.** Add indexes for queries you actually run;
do not spray indexes “just in case.”

## Mental model

The database is a correctness engine, not a dumb bag of rows.

## Do

- Forward migrations in VCS; review them like code
- Constraints for uniqueness and required relations
- Explicit transaction boundaries around multi-row writes

## Don't

- “We’ll enforce uniqueness in the service”
- Auto-commit loops that can leave half-updated pairs
- Blind `CREATE INDEX` without a query that needs it

## Citations (receipts only)

| Ref | Why | URL |
|-----|-----|-----|
| PostgreSQL constraints | Engine | https://www.postgresql.org/docs/current/ddl-constraints.html |
| DET-003 | Atomicity | academy S02 |
