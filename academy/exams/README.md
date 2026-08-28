# Examination engine (Phase 3)

Portable exam definitions for the kit. Session 4 **EX-3**: versioned YAML/JSON rubrics;
Board amends like standards.

## Layout

```text
exams/
├── README.md
├── rubric.schema.json      # machine contract (fail-closed verdict writer)
├── TEMPLATE.rubric.yaml     # copy to start a new exam
└── <employee-or-subject>/
    └── <exam-id>.rubric.yaml
```

## Rubric layers (EX-2)

1. **static** — lint, forbidden paths, secrets patterns  
2. **tests** — fixture-owned automated checks  
3. **architecture** — atlas / module boundaries  
4. **llm_eval** — adjunct only; never sole gate  
5. **adversarial** — planted violations (HOWARD/KAREN/EDITH tracks)

## Rules

- Examinee never self-grades (**EX-7**).
- Verdict schema is fail-closed (**EX-6**).
- Sandbox = disposable worktree per attempt (**EX-4**).
- Certificate pins `(employee, version, model, rubric_version)` (**EX-8**).
- First dispatcher consumer: `kind=exam` (**EX-11**).

## Status

Phase 3 kickoff — schema + template only; runner and fixtures land in follow-on slices.
