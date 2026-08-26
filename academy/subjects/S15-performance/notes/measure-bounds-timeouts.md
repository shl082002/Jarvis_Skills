# Note: Measure, bounds, timeouts

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S15 — Performance |
| **Covers** | PERF-001…003 |
| **Version** | 0.1.0 |

## What we extracted

**Measure first.** Optimize against a measured bottleneck, not folklore.
Correctness beats clever micro-opts.

**Bound the work.** List endpoints and heavy queries need pagination or hard
limits. Unbounded “load everything” is a latent outage.

**Outbound calls need timeouts.** Hanging forever on a dependency is a failure
mode you chose.

## Mental model

Performance work without evidence is speculation with merge rights.

## Do

- Capture a before metric (latency, rows, CPU) when changing hot paths
- `LIMIT` / cursor / page size on public lists
- Explicit timeout (or deadline) on HTTP/DB/RPC clients

## Don't

- Rewrite for speed with no profile or repro
- Return entire tables to the client “for now”
- Await external I/O with infinite patience

## Citations (receipts only)

| Ref | Why | URL |
|-----|-----|-----|
| DATA-004 | Indexes follow access | academy S13 |
