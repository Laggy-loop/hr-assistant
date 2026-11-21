# Changelog — Keep a Changelog style (PLATFORM-STANDARDS §7.2).
# Versions: SemVer 0.y.z until the first stable release; VERSION file is the
# single source of truth (synced to backend/pyproject.toml + frontend/package.json).

## [0.1.1-alpha] — 2026-11-21 (GATE 2 alpha)

### Added
- M4: F2 early-warning engine — minutes parser (FR-12), synthetic/ClickUp sources,
  robust baselines + CUSUM, tiering, evidence-only explanations (AT-F2-01..08)
- M5: JWT demo auth + RBAC matrix (AT-RBAC-01..03), append-only audit (AT-AUD-01),
  transparency notice + data categories (AT-NOTICE-01/02), HR tools (policy version
  upload, minutes upload, unanswered questions), Test Console 9 screens, product
  views (login, notice modal, data categories, alerts view)
- Windows automated setup (scripts/windows-setup.ps1, PS 5.1-safe) + Persian guide
  (docs/GETTING-STARTED-fa.md)

## [0.1.2-alpha] — 2026-11-21 (frontend serving patch)

### Fixed
- Frontend container served by nginx (production build) instead of the Vite dev
  server — fixes intermittent SIGBUS crashes of the node dev process on
  memory-constrained hosts (user-reported: nothing up on localhost)
- /api and /dev are proxied same-origin in BOTH serving modes (nginx in the
  container, Vite proxy in host dev) — fixes the browser getting 404s for API calls
- api container: VERSION file copied; settings.version reads it (§7.2 single
  source of truth) — /api/v1/meta now reports 0.1.1-alpha+
- frontend healthcheck uses 127.0.0.1 (localhost resolved to ::1 and nginx
  listens IPv4-only -> false unhealthy)

### Hardened
- windows-setup.ps1: auto-starts Docker Desktop, compose up --wait with loud
  failure diagnostics, verifies BOTH :8000/health and :5173 before claiming success

## [0.2.0-alpha] — 2026-11-21 (M6 graphs + two-corpus knowledge base)

### Added
- M6: LangGraph graphs — answer graph (retrieve→generate→verify_respond) in
  features/qa/graph.py; alert graph with tier-C HR interrupt/resume and checkin
  graph (ask→interrupt→persist) in features/alerts/graph.py; PostgresSaver
  checkpointer (same DB, §7) via platform/graph_runtime; feature modules expose
  lazy graph factories (graphs()).
- Knowledge-base taxonomy (v0.2.0): document.category = company_policy |
  labor_ministry (migration 0005); citations now name the source bucket; upload
  endpoint accepts category; synthetic Ministry-of-Labor reference corpus
  (clearly marked NOT the official legal text) + golden questions g16-g18.
- Frontend: api/dev same-origin proxy in Vite dev server.

## [0.2.1-alpha] — 2026-11-21 (chat no-response patch + host-api mode)

### Fixed (user-reported: chat returns 500 / no response)
- fastembed was MISSING from runtime dependencies after the layout restructure
  (tests use mock embeddings and never caught it) -> every /qa/chat crashed with
  ModuleNotFoundError inside the api container. Restored as a main dependency.
- httpx was dev-only but the LLM providers import it at runtime -> would crash
  right after the embeddings fix. Moved to main dependencies.
- Empty env trap: .env ships optional keys as empty values (EMBED_MODEL=,
  FASTEMBED_CACHE_DIR=); os.environ.get returned the empty string instead of the
  default -> model id became "" -> ValueError. All cache/model env reads now use
  `or default` chains.

### Changed
- frontend nginx conf is now an envsubst template: API_UPSTREAM selects the
  backend (api:8000 in compose; host.docker.internal:8000 for host-api mode).
- make dev-host: postgres+frontend in compose, FastAPI on the HOST - the
  e5 embedding model cannot load reliably inside the 2GB-capped WSL VM on
  memory-constrained machines; host mode keeps the demo usable and fast.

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
