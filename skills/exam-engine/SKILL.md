---
name: exam-engine
description: Phase 3 examination engine — sandboxed exams, fail-closed verdicts, certificates, kind=exam dispatch wire. Use when running exams, grading rubrics, issuing certificates, or wiring work-orders with kind=exam.
---

# Examination engine (Phase 3)

Session 4 rulings EX-1…EX-11. The exam engine is the **dispatcher with training wheels** — first consumer is `kind=exam` (WO-10 scoped).

## CLI

From kit root (or install path):

```bash
bin/exam sandbox create|destroy <attempt_id> [fixture_dir]
bin/exam promote <work-order.json>     # kind=exam only
bin/exam grade <rubric> <sandbox> <attempt_id> <wo_id> [grader]
bin/exam verdict validate <verdict.json>
bin/exam cert issue|check ...
bin/exam run <work-order.json>         # promote → grade → verdict
```

Workroom scratch: `.jarvis/scratch/exams/` · work orders: `.jarvis/run/exams/`.

## Laws

- **Certificate rule (EX-1):** no headless client work without valid personnel certificate for (employee, model, scope).
- **Verifier ≠ examinee (EX-7):** grader must differ from employee in verdict JSON.
- **Fail-closed (EX-6):** missing verdict fields ⇒ `error`, not soft pass.
- **Sandbox (EX-4):** one disposable directory per attempt; destroy on close.
- **Narrower wins (EX-5):** exam tool/network allowlist ∩ employee Contract.

## Rubrics

`academy/exams/<employee>/EX-*.rubric.yaml` + `fixture:` path under `academy/exams/fixtures/`.

## Personnel

`docs/personnel/<employee>.yaml` — certificates issued only through `bin/exam cert issue`.

## Tests

```bash
bash tests/test-exam-engine.sh
```

## Not in v1

Full P2 `control.db` queue wired (`bin/exam` syncs work orders; `bin/control get-next-work`) · KAREN/HOWARD/PEPPER exams · all 74 re-certs · live headless examinee runs (Deploy).
