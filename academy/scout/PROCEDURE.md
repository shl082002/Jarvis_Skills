# Scout procedure

## When to run

- Empty or thin `STANDARD-SLOTS.md` on an active subject
- Principal asks to strengthen evidence for a domain
- Recurring defect suggests a missing standard

## Steps

1. **Slot first.** Name the slot IDs and titles in `STANDARD-SLOTS.md` (`draft`).
2. **Allowlist sources.** Add only durable refs to `SOURCES.md` (specs, official
   docs, org baselines). No random blog spam.
3. **Extract.** Write/update `notes/*.md` with what we teach — not a URL dump.
4. **Draft cards.** Create `standards/<ID>.md` with `status: candidate`.
5. **Register.** Add rows to `registry.yaml` as `candidate` (not approved).
6. **Board.** Principal + Architect promote → `approved`, or reject/revise.
7. **Catalog.** Update `CATALOG.md` when approved.

## Forbidden

- Auto-approving from research
- Assigning “go read this book” as the lesson
- Putting project domain law into kit Academy (use `project-context`)
