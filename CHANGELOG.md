# Changelog — Keep a Changelog style (PLATFORM-STANDARDS §7.2).
# Versions: SemVer 0.y.z until the first stable release; VERSION file is the
# single source of truth (synced to backend/pyproject.toml + frontend/package.json).

## [Unreleased]

### Added
- PLATFORM-STANDARDS adoption: standard repo layout (`backend/src/hr_assistant/` with
  core/platform/features layers), feature registry + flags + `/api/v1/meta`, guarded
  `/dev/*` routes (AT-ENV-01), injectable `Clock`, fake LLM provider with payload
  recorder, problem-details errors.
- Repo tooling: pre-commit (ruff + gitleaks + mypy + import-linter + version/synthetic
  guards), CI workflow, VERSION/CHANGELOG sync script, OpenAPI snapshot script,
  `make lint/typecheck/format/test-unit/test-integration/test-contract/seed/reset`.

## [0.1.0-alpha] — 2026-11-20 ("Alpha test 0.1")

### Added
- M0: repo scaffold — FastAPI health, RTL frontend shell (Vite + React + TS +
  Tailwind v4 + Vazirmatn), compose stack (api/frontend/postgres+pgvector),
  Makefile, config skeletons (all DEMO_DEFAULT).
- M1: full BUILD-SPEC §3 DB schema + Alembic; Persian normalizer (hazm, idempotent);
  deterministic synthetic generator (fictional people, 12-week timelines, 3 policy
  docx × v1/v2 differing in exactly one clause, minutes Format A, golden set);
  LLM adapter with IdentityRegistry privacy guard (AT-LLM-01); pseudonymization.
- M2: F1 ingestion + hybrid retrieval (dense pgvector/HNSW + lexical tsvector, RRF) —
  AT-F1-01 pass (hit-rate 1.0 in v1 and v2 phases).
- M3: F1 answer pipeline — citation verification, «نمی‌دانم» + escalation (FR-04),
  version switching (FR-03), personal-data stub (FR-05); POST /chat; GATE 1 demo
  passed with a real LLM. 52 tests green.

### Decisions
- ADR-0001 frontend baseline (Vazirmatn OFL, Tailwind v4, Vite)
- ADR-0002 embeddings via fastembed multilingual-e5-large (BGE-M3 unavailable in ONNX)
