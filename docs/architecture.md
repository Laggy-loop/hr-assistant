# Architecture — HR assistant prototype

Read AGENTS.md → docs/BUILD-SPEC.md → docs/PLATFORM-STANDARDS.md first. This file
documents how the code is organised and how to extend it (§2.3 of PLATFORM-STANDARDS).

## Layers (dependency rules — enforced by import-linter in CI)

```
features → platform → core        (never the reverse; features never import each other)
```

- **core/** — pure building blocks: settings (env/.env), errors (problem-details),
  structured logging, injectable `Clock`, ids/pseudonymization (`core.ids`), Persian
  text normalizer (`core.persian_text`), server-side Persian strings (`core.i18n`).
- **platform/** — shared infrastructure: DB (models + session + seed), LLM adapter
  (+ fake/anthropic/openai_compat providers + privacy recorder), feature registry
  (`FeatureModule`, flags loader), in-process `EventBus`.
- **features/** — the product features, each hexagonal:
  - `features/qa/` (F1 cited Q&A): `domain/` (pure fusion + citation verification),
    `ports.py` (`PersonalDataSource`), `service.py` (the F1 pipeline),
    `adapters/` (docx parse, ingest, hybrid retrieve, embeddings, personal source,
    question repo), `api.py` (thin router), `schemas.py` (API models), `public.py`,
    `module.py`.
  - `features/alerts/` (F2 early warning): populated in M4/M5; `ports.py` defines
    `SignalSource`.
  - `features/_template/` — copy-me skeleton for new features.
- **api/** — composition: app factory (mounts enabled features under `/api/v1/<name>`,
  `/api/v1/meta`, guarded `/dev/*`), dependencies, dev routes.

## API surface

- Base `/api/v1`; `/health` stays at the root for orchestration healthchecks.
- `GET /api/v1/meta` → `{version, env, enabled_features}` (frontend feature gating).
- Errors are RFC-9457 problem details `{type, title, status, detail, code}`.
- The committed `openapi.json` (regenerate: `uv run --project backend python scripts/gen_openapi.py`)
  is the contract snapshot; the frontend types are generated from it
  (`npm run gen:api`); CI fails on drift of either.

## Feature flags

`config/flags.yaml` (all numeric/boolean tunables DEMO_DEFAULT), env override
`HR_FLAG_<NAME>=1|0`. Disabled features are not mounted; meta reflects reality.

## Adding a feature (checklist)

1. Copy `features/_template` + `frontend/src/features/_template`; rename.
2. Add domain/ports/service/adapters/api/schemas; register in `features/registry.py`;
   add the flag in `config/flags.yaml` (default OFF).
3. Alembic revision(s) for its own tables only (forward-only; expand/contract).
4. Permissions + RBAC rows + audit actions (M5 machinery).
5. Tests: unit (pure), integration (DB + fake LLM), contract (ports); e2e if user-visible.
6. Synthetic fixtures (`synthetic: true` marker); eval updates if answers change.
7. Update BUILD-SPEC (FR/AT ids) + CHANGELOG; PR; CI green; GATE.

## Data model notes

- `document` rows are per version (composite PK `doc_id + version`, FR-03); `chunk`
  references `(doc_id, version)` and carries the pgvector embedding + generated
  `text_tsv` for the lexical leg.
- Person references are only `pid` (HMAC — `core.ids`); display names live solely in
  `person_identity` and are hard-blocked from LLM payloads by the adapter.
- Question/answer/escalation PKs are the shared `q_id` (one answer/escalation per
  question, BUILD-SPEC §3).
- Document/chunk ids are content-addressed (`doc-leave:v2:ماده-3`) — they identify
  policy content, not software entities; entities (question, alert, …) use UUID-based
  ids. See ADR-0004.

## Graphs (M6)

LangGraph graphs live inside each feature's `graph.py` with the Postgres
checkpointer; until then `features/qa/service.py` runs the F1 pipeline as plain
functions (documented cut-first candidate, BUILD-SPEC §14).
