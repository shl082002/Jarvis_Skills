# Academy gate — approved standards on the diff

Walk this **after** `ci-blind.md` when the install has an Academy
(`.jarvis/kit/academy/` or kit `academy/`).

## Resolve

1. Open `academy/registry.yaml` (installed kit first).
2. Only **`status: approved`** IDs are company law.
3. Map the diff to subjects (examples):
   - frontend UI → S09–S12
   - API / realtime → S05
   - errors / logging → S07
   - data / migrations → S13
   - boundaries / services → S14
   - perf → S15
   - local Docker / svc → S16
   - cloud / IAM → S17
   - agent/kit process → S18
   - git/process → S03
   - security → S08
   - tests → S06
4. Open the relevant **law cards** under `subjects/…/standards/`. Notes teach;
   cards enforce.

## What to report

For each relevant approved standard that the change touches:

| Grade | When |
|-------|------|
| **defect** | Clear violation of an approved principle |
| **risk** | Ambiguous; needs principal/Architect ruling |
| **ok** | Explicitly checked and satisfied (optional to list) |

Cite **standard ID** (`CSS-RESP-002`, `API-005`, …) with file:line.

## Honesty

- Missing Academy install → skip this gate; say so once.
- Do not invent IDs. Do not treat `candidate`/`draft` as law.
- Domain overlays (`WORKROOM/context/standards/`) are extra — cite with project prefix.
