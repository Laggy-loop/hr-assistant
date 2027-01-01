# Changelog — Keep a Changelog style (PLATFORM-STANDARDS §7.2).
# Versions: SemVer 0.y.z until the first stable release; VERSION file is the
# single source of truth (synced to backend/pyproject.toml + frontend/package.json).

## [Unreleased]

## [0.3.0-alpha] — 2027-01-01

### Added
- M7 end-to-end: Playwright project in `e2e/` (AT-DEMO-01 + AT-DEMO-02, 6 tests), a
  disposable deterministic stack `infra/docker-compose.test.yml` (fake LLM + mock
  embeddings, tmpfs Postgres, no API key), `make test-e2e`, and an `e2e` CI job on
  every PR (ADR-0005)
- `make demo`: a stack with the seeded demo dataset + `docs/DEMO-fa.md`, the
  seven-beat presenter script (the same beats the e2e automates);
  `DEMO_STACK=disposable` forces the deterministic stack even next to a running
  dev stack (a demo must not depend on the model being reachable)
- The alerts view, the transparency notice and "my data categories" are mounted in
  the app shell (shipped as components in M5, never routed)
- Alerts API and view carry `display_name` for the roles allowed alert details
  (manager own team, HR); withheld for the CEO while QUESTIONS Q7 is open
- Admin console: "Unanswered questions" tab (HR) and a recompute button in the F2
  inspector, so those two demo beats have a UI
- Jalali dates in product views through jalaali-js behind one helper (ADR-0006):
  date fields (citation chips, evidence windows) and ISO dates quoted inside the
  server-built alert explanation
- Scripted fake LLM (`LLM_FAKE_SCRIPT`): canned replies keyed by question, so the
  answered path can run offline; the product's verification layers stay in charge
- `POST /dev/seed` and `/dev/reset` build the whole demo dataset (people, demo
  accounts, golden set, policy corpus at v1 while the knowledge base is empty)
- `scripts/release.sh` renames the CHANGELOG "Unreleased" section and refuses
  unsafe releases; `make release VERSION=…` passes the version through

### Fixed
- The LLM privacy guard was inert in the running app (the adapter's identity
  registry was never populated): display names are registered at startup, a
  question containing a colleague's name is refused before any model call
  (`person_name`), and a name reaching the adapter surfaces as a typed 422 problem
- `POST /dev/reset` wiped the demo accounts (TRUNCATE cascades into app_user); it
  now re-seeds the full dataset
- F2 depended on the wall clock: the frozen synthetic timeline is now evaluated as
  of its own reference date (`meta.json`), so "new hire" tiers no longer drift as
  the calendar moves (the suite had started failing on 2026-12-07)
- Demo data paths resolve from the repo root, so seeding and recompute work inside
  the api container (read-only mounts in compose)
- Grounding and F2 tests own their state (knowledge base / F2 tables) instead of
  depending on what a previous run left in a persistent dev database
- The document category was validated on upload and then never stored: every
  document was filed as `company_policy`, so the per-category knowledge-base
  access filter and the citation label had no effect. It is stored now, and the
  synthetic policy documents declare their category in the file itself
- Every chunk recorded `embed_model = "unknown"`, which blinded the retrieval
  guard against a knowledge base mixing embedding models; chunks now carry the
  model id that embedded them
- `make dev-host` started the api container through the frontend's compose
  dependency and it took :8000 from the host uvicorn; host-API mode now runs no
  api container
- A second, stale "Unreleased" heading in the CHANGELOG (content shipped in
  v0.1.1-alpha)
- An LLM provider out of credit (HTTP 402) was reported as an unreadable answer;
  it is now the typed 503 `llm_quota_exceeded` with a title that names the account
  problem
- `/dev/reset` truncated first and asked later: with the generated corpus missing
  it left an empty database and a 500. It now answers 503 before touching anything
- The transparency notice used the Arabic kaf ("خودكاری") in the sentence about
  automated decisions

### Changed
- `make test` runs the integration tests on their own database (`hr_test`), recreated
  empty before every run like CI — a test run no longer touches the dev stack's
  database. Chunks ingested before this change carry the label `unknown`: re-seed
  once (`make demo`)

## [0.2.3-alpha] — 2026-11-28 (admin console + KB PDF upload with review)

### Added
- Demo test accounts (کاربر/مدیر/منابع انسانی/مدیرعامل, password تست) seeded
  idempotently in dev/test/demo; login page is the credentials form only
- «کنسول مدیریت» as a role-gated header button (manager | HR | CEO); Role
  Switcher tab removed from the console
- Knowledge-base PDF upload (pypdf, per-page chunks) with the mandatory
  review-before-register flow: preview stores a draft + shows the extracted
  text, confirm registers it; KB endpoints are HR/CEO-only; docs inventory

## [0.2.2-alpha] — 2026-11-27 (SRS v0.2.2: M6.1–M6.5)

### Added
- M6.1: validated LLM settings (empty-env startup error names LLM_PROVIDER),
  typed LLM errors → 502/503/504 Persian problem-details, one httpx client per
  process, retry/backoff + structured-output ladder, /health llm field +
  /api/v1/health/llm + UI status dot, make llm-models / make llm-smoke
- M6.2: fixed §3 answer graph on /qa/chat (FR-GRAPH-01..07), question.trace +
  escalation.reason (migration 0006), conversation_id thread keys with a
  process-wide PostgresSaver, llm_error propagation (D3/D5)
- M6.3: JWT auth — app_user/revoked_token (migration 0007), argon2id,
  login/refresh(rotation)/logout, jti denylist, pilot JWT-secret refusal,
  login rate limit, token-only identity on /api/v1 (D6), identity ports
  (local + ERP/Saman stubs), HR user admin + audited changes, memory-token
  frontend with httpOnly refresh cookie
- M6.4: five grounding layers (scope classifier, retrieval gate, claims schema,
  quote-exact grounding judge, numbers check), text guardrails (PII redaction,
  injection/other-person refusal, output checks), KB provenance
  (source_sha256/409, token_count, embed_model, kb_access — migration 0008),
  60-item Persian golden set + /api/v1/qa/golden + HR UI button,
  eval/eval_f1_alpha.py with hallucination/false-refusal gates
- M6.5: release notes with the measured golden-set report (real model)

### Fixed
- chat 500-class failures: LLM outages now map to typed 502/503/504 problems;
  kb_access seed determinism on fresh databases (CREATE TABLE IF NOT EXISTS)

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
- PLATFORM-STANDARDS adoption: standard repo layout (`backend/src/hr_assistant/` with
  core/platform/features layers), feature registry + flags + `/api/v1/meta`, guarded
  `/dev/*` routes (AT-ENV-01), injectable `Clock`, fake LLM provider with payload
  recorder, problem-details errors.
- Repo tooling: pre-commit (ruff + gitleaks + mypy + import-linter + version/synthetic
  guards), CI workflow, VERSION/CHANGELOG sync script, OpenAPI snapshot script,
  `make lint/typecheck/format/test-unit/test-integration/test-contract/seed/reset`.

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
