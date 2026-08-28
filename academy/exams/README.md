# Examination engine (Phase 3) — COMPLETE v1 · 2026-08-28

Portable exam definitions for the kit. Session 4 **EX-1…EX-11**.

## Layout

```text
exams/
├── README.md
├── rubric.schema.json
├── verdict.schema.json
├── work-order.schema.json
├── lib/                    # fail-closed validators
├── fixtures/               # sandbox seeds per exam
├── friday/                 # FRIDAY exam rubrics (3)
├── edith/                  # EDITH exam rubrics (1)
├── recert-pilot/           # 8 standard re-cert rubrics (P3-11)
└── TEMPLATE.rubric.yaml

bin/exam                    # CLI: sandbox · promote · grade · cert · run
docs/personnel/             # certificate mirror (EX-8)
skills/exam-engine/         # operator skill
```

## Rubric layers (EX-2)

1. **static** — forbidden paths, required files/strings  
2. **tests** — fixture-owned automated checks  
3. **architecture** — atlas / module boundaries  
4. **llm_eval** — adjunct only; never sole gate  
5. **adversarial** — planted violations  

## Rules

- Examinee never self-grades (**EX-7**).
- Verdict schema is fail-closed (**EX-6**).
- Sandbox = disposable directory per attempt (**EX-4**).
- Certificate pins `(employee, version, model, rubric_version)` (**EX-8**).
- First dispatcher consumer: `kind=exam` (**EX-11**).

## Quick start

```bash
bash tests/test-exam-engine.sh
bin/exam run .jarvis/run/exams/wo-example.json
```

## Done when (Roadmap Phase 3)

- [x] Rubric + verdict schema  
- [x] Sandbox harness + `bin/exam` runner  
- [x] FRIDAY exams #1–3 + EDITH exam #1 rubrics/fixtures  
- [x] Personnel files + cert writer (FRIDAY/EDITH v1.1.0 on passing dry-run)  
- [x] Re-cert pilot batch (8 standards)  
- [x] Tests rubric layer executed when declared (FRIDAY-002)
- [x] Personnel files clean (no ephemeral test paths in kit)
- [x] Re-cert pilot smoke (TEST-001 rubric grades)
- [ ] Live headless examinee Deploy (founder) — engine ready; certs on Deploy
