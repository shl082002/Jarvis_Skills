# Note: Testing discipline

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S06 — Testing & verification |
| **Covers** | TEST-001…004 |
| **Version** | 0.1.0 |

## What we extracted

**Test behavior users/contracts care about**, not private implementation details
that churn with refactors (class names, exact call order of internals).

**Deterministic by default.** Control time, randomness, and network. Flakes destroy
trust in CI and train people to ignore red builds.

**Critical paths first.** Auth, money/ledger-adjacent flows, and public API
contracts deserve automated tests before decorative UI chrome.

**Failures must teach.** Assert messages and test names state intent so a red CI
row is actionable.

## Mental model

A test is a specification that runs. If it is flaky or opaque, it is liability.

## Do

- Arrange–Act–Assert with clear names
- Fake clocks / seeded RNG / mocked HTTP at the boundary
- Cover the happy path + one important failure for critical modules

## Don't

- Snapshot entire pages as the only contract
- Hit real third-party networks in unit tests
- `expect(true).toBe(true)` placeholders left merged

## Citations (receipts only)

| Ref | Why | URL |
|-----|-----|-----|
| Testing Library principles | Behavior | https://testing-library.com/docs/guiding-principles |
| verify-live skill | Live vs automated rungs | skills/verify-live |
