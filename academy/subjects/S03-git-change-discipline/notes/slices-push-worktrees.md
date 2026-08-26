# Note: Slice branches, push ceiling & worktrees

> Extracted curriculum. Study this file — citations are receipts only.

| Field | Value |
|-------|-------|
| **Subject** | S03 — Git & change discipline |
| **Covers** | GIT-001, GIT-002, GIT-003, GIT-004, GIT-005 |
| **Version** | 0.1.0 |
| **Updated** | 2026-08-26 |

## What we extracted

**One slice = one branch = one shippable unit.** Branch names follow
`BRANCH_PREFIX<slice-name>`. Tangled multi-concern branches can’t be reviewed or
reverted cleanly.

**Agents never push mainline** (main/master/dev). Ceiling is feature branch →
remote, and only on a fresh principal grant. Force-push is denied.

**Commits are atomic** and state *what + why*, not “WIP” / “fix”.

**Ledger records working branches** (stack order, tip, contents, push state).
Git is the map; the ledger is the index agents must not invent from memory.

**Builds use isolated worktrees** — not the tree a live dev server is serving.
Docking to the live tree is a deliberate end-of-slice act.

## Mental model

History is forensic. Branches are inventory. The principal owns mainline.

## Do

- Cut a slice branch; record it in `WORKROOM/LEDGER.md`
- Atomic commits with purpose
- `git worktree add` for implementation when a server is live elsewhere

## Don't

- Push `main` / force-push from an agent session
- One branch mixing unrelated features
- Checkout feature-x under a hot-reloading app tree mid-session

## Examples

### Good

```text
jarvis/academy-notes-org — only Academy org changes
Ledger line: tip, LOCAL-ONLY, contents summary
```

### Bad

```text
git push origin main
Branch with UI + schema + drive-by README
```

## Edge cases / judgment

- Deploy ≠ enable (flags) — related planned slot GIT-006.
- Trivial throwaway branches <1h: prefer still recording if shared.

## Citations (receipts only)

| Ref | Why we trust it | URL |
|-----|-----------------|-----|
| JARVIS.md laws 3, 12, 17 | Charter | JARVIS.md |
| build-discipline skill | Slice / worktree / push | skills/build-discipline |
| git-ledger skill | Ledger format | skills/git-ledger |
