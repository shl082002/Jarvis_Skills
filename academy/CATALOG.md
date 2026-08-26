# Academy catalog

Map of subjects → notes → standards.  
**Law** = `subjects/<slug>/standards/<ID>.md` · **Teach** = `subjects/…/notes/` · **Cite** = SOURCES / Citations  
**Resolve by ID** = [`registry.yaml`](./registry.yaml)

## How to use

1. Find the subject (or look up ID in the registry).  
2. Open the **note** to learn.  
3. Cite the **standard ID** to enforce (`subjects/…/standards/<ID>.md`).  
4. Do not assign external URLs as homework.

---

## Active subjects

### S01 — Code quality · `subjects/S01-code-quality/`

| Note | Standards |
|------|-----------|
| [notes/fail-fast-and-errors](subjects/S01-code-quality/notes/fail-fast-and-errors.md) | [CQ-001](subjects/S01-code-quality/standards/CQ-001.md), [CQ-002](subjects/S01-code-quality/standards/CQ-002.md) |

### S02 — Deterministic systems · `subjects/S02-deterministic-systems/`

| Note | Standards |
|------|-----------|
| [notes/determinism-atomicity-events](subjects/S02-deterministic-systems/notes/determinism-atomicity-events.md) | DET-001…004, [EVT-001](subjects/S02-deterministic-systems/standards/EVT-001.md) |

### S03 — Git & change discipline · `subjects/S03-git-change-discipline/`

| Note | Standards |
|------|-----------|
| [notes/slices-push-worktrees](subjects/S03-git-change-discipline/notes/slices-push-worktrees.md) | [GIT-001](subjects/S03-git-change-discipline/standards/GIT-001.md)…005 |

### S04 — TypeScript · `subjects/S04-typescript-code-quality/`

| Note | Standards |
|------|-----------|
| [typescript-boundaries](subjects/S04-typescript-code-quality/notes/typescript-boundaries.md) | TS-001…003 |

### S05 — API design & contracts · `subjects/S05-api-design-contracts/`

| Note | Standards |
|------|-----------|
| [notes/contracts-gateway-realtime](subjects/S05-api-design-contracts/notes/contracts-gateway-realtime.md) | API-001…005, [WS-001](subjects/S05-api-design-contracts/standards/WS-001.md) |

### S06 — Testing & verification · `subjects/S06-testing-verification/`

| Note | Standards |
|------|-----------|
| [testing-discipline](subjects/S06-testing-verification/notes/testing-discipline.md) | TEST-001…004 |

### S07 — Error handling & observability · `subjects/S07-error-handling-observability/`

| Note | Standards |
|------|-----------|
| [errors-and-observability](subjects/S07-error-handling-observability/notes/errors-and-observability.md) | OBS-001…004 |

### S08 — Security · `subjects/S08-security/`

| Note | Standards |
|------|-----------|
| [secrets-and-trust-boundaries](subjects/S08-security/notes/secrets-and-trust-boundaries.md) | SEC-001…004 |

### S09 — React & frontend architecture · `subjects/S09-react-frontend-architecture/`

| Note | Standards |
|------|-----------|
| [server-vs-client-state](subjects/S09-react-frontend-architecture/notes/server-vs-client-state.md) | FE-ARCH-001…003 |
| [single-source-and-composition](subjects/S09-react-frontend-architecture/notes/single-source-and-composition.md) | FE-ARCH-004…005 |

### S10 — CSS & responsive layout · `subjects/S10-css-responsive-layout/`

| Note | Standards |
|------|-----------|
| [fluid-sizing-tokens-viewports](subjects/S10-css-responsive-layout/notes/fluid-sizing-tokens-viewports.md) | CSS-RESP-001,002,003,005 |
| [media-vs-container-queries](subjects/S10-css-responsive-layout/notes/media-vs-container-queries.md) | CSS-RESP-004 |

### S11 — Accessibility · `subjects/S11-accessibility/`

| Note | Standards |
|------|-----------|
| [semantic-keyboard-focus](subjects/S11-accessibility/notes/semantic-keyboard-focus.md) | A11Y-001…003 |
| [names-and-color](subjects/S11-accessibility/notes/names-and-color.md) | A11Y-004…005 |

### S12 — UI/UX & product feel · `subjects/S12-ui-ux-product-feel/`

| Note | Standards |
|------|-----------|
| [four-states-honesty-hierarchy](subjects/S12-ui-ux-product-feel/notes/four-states-honesty-hierarchy.md) | UX-001…005 |

### S13 — PostgreSQL & data modeling · `subjects/S13-postgresql-data-modeling/`

| Note | Standards |
|------|-----------|
| [relational-data-discipline](subjects/S13-postgresql-data-modeling/notes/relational-data-discipline.md) | DATA-001…004 |

### S14 — System design & service boundaries · `subjects/S14-system-design/`

| Note | Standards |
|------|-----------|
| [boundaries-and-coupling](subjects/S14-system-design/notes/boundaries-and-coupling.md) | SYS-001…004 |

### S15 — Performance · `subjects/S15-performance/`

| Note | Standards |
|------|-----------|
| [measure-bounds-timeouts](subjects/S15-performance/notes/measure-bounds-timeouts.md) | PERF-001…003 |

### S16 — Docker & local/dev infra · `subjects/S16-docker-local-dev/`

| Note | Standards |
|------|-----------|
| [local-stack-hygiene](subjects/S16-docker-local-dev/notes/local-stack-hygiene.md) | DOCK-001…003 |

### S17 — Cloud deployment (AWS-shaped) · `subjects/S17-aws-deployment/`

| Note | Standards |
|------|-----------|
| [cloud-deploy-hygiene](subjects/S17-aws-deployment/notes/cloud-deploy-hygiene.md) | AWS-001…003 |

### S18 — Agent engineering & kit process · `subjects/S18-agent-engineering/`

| Note | Standards |
|------|-----------|
| [agent-kit-discipline](subjects/S18-agent-engineering/notes/agent-kit-discipline.md) | AGENT-001…004 |

---

## ID prefixes → subject

| Prefix | Subject folder |
|--------|----------------|
| CQ- | S01-code-quality |
| DET- / EVT- | S02-deterministic-systems |
| GIT- | S03-git-change-discipline |
| TS- | S04-typescript-code-quality |
| API- / WS- | S05-api-design-contracts |
| TEST- | S06-testing-verification |
| OBS- | S07-error-handling-observability |
| SEC- | S08-security |
| FE-ARCH- | S09-react-frontend-architecture |
| CSS-RESP- | S10-css-responsive-layout |
| A11Y- | S11-accessibility |
| UX- | S12-ui-ux-product-feel |
| DATA- | S13-postgresql-data-modeling |
| SYS- | S14-system-design |
| PERF- | S15-performance |
| DOCK- | S16-docker-local-dev |
| AWS- | S17-aws-deployment |
| AGENT- | S18-agent-engineering |

There is **no** top-level `academy/standards/` dump — only subject-owned folders.
No stub subjects remain in v1 faculty set (S01–S18).

There is **no** top-level `academy/standards/` dump — only subject-owned folders.
