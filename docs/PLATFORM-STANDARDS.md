# PLATFORM-STANDARDS — test environment, UIs, extensibility, standards, repo & first release

Addendum to `docs/BUILD-SPEC.md`. Audience: coding agents. Read after AGENTS.md and BUILD-SPEC.
**Precedence:** where this file defines directory layout, naming or tooling, it **supersedes** the path conventions in BUILD-SPEC and AGENTS.md (they were updated to match). Product behavior is still defined by BUILD-SPEC.
Legend: **MUST** required · **TBD** undecided (stub + `docs/QUESTIONS.md`, never guess) · **ADR** = write `docs/decisions/NNN-title.md` for any deviation.

---

## 1. Standard repository layout (MUST)

```
repo-root/
├─ AGENTS.md  CLAUDE.md  README.md  CHANGELOG.md  VERSION  Makefile
├─ .gitignore  .editorconfig  .env.example  .pre-commit-config.yaml
├─ .github/workflows/ci.yml
├─ docs/
│  ├─ PRD-hr-assistant-fa.md  BUILD-SPEC.md  PLATFORM-STANDARDS.md  QUESTIONS.md
│  ├─ architecture.md  runbook.md
│  ├─ decisions/            # ADRs: 001-title.md ...
│  └─ release-notes/        # v0.1.0.md ...
├─ config/                  # app.yaml, signals.yaml, retrieval.yaml, flags.yaml  (all numeric values DEMO_DEFAULT)
├─ backend/
│  ├─ pyproject.toml
│  ├─ migrations/           # Alembic, forward-only
│  ├─ src/hr_assistant/
│  │  ├─ core/              # settings, errors, logging, clock, ids/pseudonymization, persian text util, server i18n
│  │  ├─ platform/          # db, llm (adapter + providers), auth/rbac, audit, graphs runtime, events, feature registry
│  │  ├─ features/
│  │  │  ├─ qa/             # F1
│  │  │  ├─ alerts/         # F2
│  │  │  └─ _template/      # skeleton for new features (see §2)
│  │  ├─ api/               # app factory, router mounting via registry, dependencies, dev routes (guarded)
│  │  └─ main.py
│  └─ tests/                # unit/  integration/  contract/
├─ frontend/
│  ├─ package.json  vite config  tsconfig (strict)
│  └─ src/
│     ├─ app/               # shell, router, providers
│     ├─ shared/            # ui components, api client (typed), i18n (fa.ts), rtl helpers, design tokens
│     ├─ features/          # chat/, alerts/, notice/, hr-tools/   (+ _template/)
│     └─ console/           # Test Console (see §6.2), dev/test/demo only
├─ e2e/                     # Playwright
├─ eval/                    # golden sets, scripts, reports/
├─ data/synthetic/          # generator, seeds, fixtures (every fixture marked synthetic: true)
└─ infra/                   # docker-compose.yml, docker-compose.test.yml, Dockerfiles, scripts/
```
Mapping from old BUILD-SPEC paths: `backend/rag`→`features/qa`, `backend/signals`→`features/alerts`, `backend/agents`→`platform/llm` + each feature's `graph.py`, `backend/api`→`api/`, `backend/db`→`platform/db` + `migrations/`.

### Dependency rules (MUST, enforce in CI)
`features → platform → core`. Never the reverse. A feature MUST NOT import another feature's internals; cross-feature use goes through the other feature's `public.py` (service interface) or in-process events (`platform/events.py`). Enforce with an import-boundary check (e.g. import-linter; choose in ADR).

### Inside each backend feature (hexagonal, MUST)
```
features/<name>/
├─ domain/        # pure logic and entities; no I/O, no framework imports
├─ ports.py       # Protocols for what the feature needs (e.g. SignalSource, PersonalDataSource)
├─ service.py     # use cases; orchestrates domain + ports
├─ adapters/      # DB, LLM, file, external-system implementations of ports
├─ graph.py       # LangGraph graphs (if any)
├─ api.py         # FastAPI router (thin: parse → call service → map errors)
├─ schemas.py     # API request/response models (Pydantic), separate from ORM and domain models
├─ public.py      # the only surface other features may import
├─ module.py      # FeatureModule registration (see §2)
└─ tests/         # unit tests colocated or under backend/tests/<name>/
```

---

## 2. Extensibility: adding features later (MUST)

Goal: future features (profile F3, matching F4, learning F5, dashboard F6, tests F7) plug in **without editing existing features**.

### 2.1 FeatureModule contract
Each feature exposes one `FeatureModule` in `module.py` and is listed once in `features/registry.py`:
- `name` (stable id, e.g. `qa`), `version` (semver of its public contract)
- `router()` mounted under `/api/v1/<name>`
- `graphs()` (optional), `permissions` (named permissions mapped to roles in config), `config_model` (Pydantic section of `config/*.yaml`)
- DB: own tables, prefixed with the feature name for new features (`profile_*`), own Alembic revisions
- `healthcheck()`
The app factory mounts only features that are enabled in `config/flags.yaml` (env override allowed). `GET /api/v1/meta` returns `{version, env, enabled_features}`; the frontend reads it to show/hide features.
The frontend mirrors this: `frontend/src/features/<name>/index.ts` exports `{id, routes, navItem, requiredPermission, flag}`; the shell builds routes and navigation from the registry.

### 2.2 Extension points (interfaces, never forks)
`SignalSource` (new signals/sources) · `PersonalDataSource` · `MinutesParser` (new minutes formats) · `DocumentLoader` (new document types) · `LLMProvider` · event subscribers (`AlertCreated`, `DocumentActivated`, …).

### 2.3 Checklist to add a feature (document this in `docs/architecture.md`)
1. Copy `features/_template` (backend) and `frontend/src/features/_template`; rename.
2. Add domain/ports/service/adapters/api/schemas; register `module.py`; add flag in `config/flags.yaml` (**default off**).
3. Add Alembic revision(s) for its own tables only (expand-only; no edits to old revisions).
4. Add permissions + RBAC matrix rows; add audit actions.
5. Add tests (unit, integration, contract for any new port) and e2e if user-visible.
6. Add synthetic fixtures; update `eval/` if it affects answers.
7. Update PRD + BUILD-SPEC (new FR-ids, ATs, milestone) and CHANGELOG; open PR; CI green; GATE.

### 2.4 Compatibility rules
- API: only additive changes inside `/api/v1`; breaking change ⇒ `/api/v2` plus deprecation note in CHANGELOG.
- DB: expand/contract migrations; never edit an applied migration; every migration has a tested upgrade path from the previous release.
- Config: new keys must have defaults; removing a key requires a deprecation release first.
- Policy-document versions (F1 content) are **not** software versions; never conflate them.

---

## 3. Data-structure and naming standards (MUST)

- **Naming:** Python/DB/JSON fields `snake_case`; classes `PascalCase`; TS types `PascalCase`, variables `camelCase` **only** in TS code (API payload fields stay snake_case; no case-mapping layer).
- **Models:** three layers kept separate: ORM models (`platform/db`/adapters), domain entities (`domain/`), API schemas (`schemas.py`). Map explicitly at boundaries.
- **IDs:** UUID strings for entities; person references are only `pid` (pseudonymous HMAC, see BUILD-SPEC §3). Never expose internal numeric ids.
- **Time:** all timestamps timezone-aware UTC (`timestamptz`); display-only conversion to Jalali in the UI; time obtained only via the injectable `Clock` (never `datetime.now()` in domain/service code).
- **Enums:** `str` enums shared via one module per feature; DB stores the string value.
- **Tables:** singular snake_case (as BUILD-SPEC §3); `created_at`/`updated_at` on every table; no hard deletes of auditable rows (use status).
- **API:** base `/api/v1`; errors as problem-details JSON `{type, title, status, detail, code}`; list endpoints paginated (`limit`, `cursor`); request/response models always typed; OpenAPI is the contract. Generate frontend API types from OpenAPI (e.g. openapi-typescript) — never hand-write DTOs twice.
- **Config:** typed settings (pydantic-settings); env vars for secrets/endpoints; YAML for tunables; `.env.example` lists every variable; no secrets in git.
- **Money/units:** none in prototype; if introduced, store integers + unit.

---

## 4. Clean-code standards (MUST; enforced by CI where possible)

**Principles:** single responsibility; small functions that do one thing (split when a function needs "and" to describe it); meaningful names over comments; comments explain *why*, not *what*; no dead or commented-out code; no magic numbers/strings (config or named constants); DRY without premature abstraction; prefer composition and Protocols over inheritance; dependency injection (constructor/`Depends`), no global mutable state; pure functions for statistics and decisions, I/O only at the edges; explicit error handling (no bare `except`, no swallowed errors; domain exceptions mapped to API errors in one place); fail fast on invalid input at the boundary; immutability by default for value objects; logging structured, no message text of users.
**Python:** type hints everywhere in `src/` (strict type check), lint + format with one tool config (e.g. ruff), docstrings on public APIs, `pytest`.
**TypeScript:** `strict` mode, ESLint + Prettier, no `any` without a justifying comment, components are presentational; logic in hooks/services; API access only via the typed client.
**Tooling (add in M0):** `pre-commit` hooks (format, lint, type check on changed files, secret scan — choose gitleaks or detect-secrets in an ADR), `make lint`, `make typecheck`, `make format`. CI MUST fail on lint, type, test, or boundary violations.
**Per-PR Definition of Done:** lint + types + tests green · new behavior has tests · docs/CHANGELOG updated · no TODO without an entry in `docs/QUESTIONS.md` or an issue · no new dependency without a line in the PR description.
**Explicitly forbidden:** copy-pasted blocks across features, business logic in API routers or React components, direct `datetime.now()`, hidden global config, silent scope creep.

---

## 5. Test environment (MUST)

### 5.1 Environments
`ENV` ∈ `dev | test | demo | pilot`. Dev-only routes (`/dev/*`) and the Test Console exist only when `ENV` ∈ `dev|test|demo`; the app MUST refuse to start them (404) when `ENV=pilot`. **AT-ENV-01:** with `ENV=pilot`, every `/dev/*` route returns 404.

### 5.2 Isolation and determinism
- `infra/docker-compose.test.yml`: Postgres+pgvector on tmpfs (throwaway), api, built frontend; **no external network by default**.
- LLM provider `fake` by default in test/demo: deterministic, records every outbound payload (used by AT-LLM-01 and the Console). Optional `live` profile uses the external API with a key from env; those tests are marked `live`, slow, **skipped by default**.
- Injectable `Clock` and seeded RNG everywhere; the synthetic generator is deterministic (same seed ⇒ identical data).
- Tests never depend on network, wall-clock time, or order.

### 5.3 Test layers and commands
| Layer | Scope | Command |
|---|---|---|
| unit | pure domain (stats, normalizer, tiering, chunking) | `make test-unit` |
| integration | DB + pgvector + feature services with fake LLM | `make test-integration` |
| contract | LLM adapter against recorded fakes; OpenAPI schema stays valid; ports/protocol conformance | `make test-contract` |
| e2e | Playwright, AT-DEMO-01 plus RBAC and notice flows | `make test-e2e` |
| eval | golden-set metrics (retrieval/citation/unknown) report to `eval/reports/` | `make eval` |
| live (opt-in) | smoke against a real LLM | `make test-live` |
`make test` = unit + integration + contract. `make seed`, `make reset`, `make demo` (compose up with seeded demo data). Coverage is reported; no numeric gate imposed (TBD).

### 5.4 CI (`.github/workflows/ci.yml`)
On every PR: lint, type check, import-boundary check, unit/integration/contract tests (Postgres with pgvector as a service container), frontend build + unit tests, OpenAPI-types-up-to-date check, version-consistency check. e2e on PR or nightly (ADR). Use a pgvector-enabled Postgres image; pin versions via lockfiles/digests after checking current official sources.

### 5.5 "No real data" guard
Every fixture/seed file carries `synthetic: true` (or a header comment). A CI check fails if a file under `data/` or `e2e/` lacks it.

---

## 6. User interfaces

### 6.1 Product UI standards (applies to BUILD-SPEC §9 views)
Persian + RTL, mobile-first responsive (many users are on phones), `lang="fa"`, design tokens in one file (colors, spacing, type scale), consistent states for **every** view (loading, empty, error, forbidden), accessible basics (keyboard navigation, focus states, labels, adequate contrast), all strings via `fa.ts`, typed API client only, feature-folder structure, routes/nav built from the feature registry, no business logic in components. Citation chips are real links/popovers to the clause text.

### 6.2 Test Console (`/console`, dev|test|demo only) — MUST
Purpose: let a human verify behavior and demo it without touching the database. Internal tool: English labels allowed, RTL not required. Backed by guarded `/dev/*` routes: `POST /dev/seed`, `POST /dev/reset`, `POST /dev/clock/advance`, `POST /dev/impersonate`, `GET /dev/llm-payloads`, `GET /dev/retrieval-trace/{q_id}`, `POST /dev/eval/run`.
Screens:
1. **Scenarios & data** — list seeded personas (`P-INTRO`, `P-TALK`, `P-NEW`, `P-MGR`, `P-CTRL`, informal person), one-click seed/reset.
2. **Time travel** — advance the fake clock by weeks, recompute signals, see what changed.
3. **F1 inspector** — for any question: retrieved chunks with scores, version filter applied, verifier verdict, final answer + citations, redacted prompt.
4. **F2 inspector** — per person: signal series, own baseline, deviations, combined evidence, tier, **and "why no alert" reasons** (e.g. single-signal blip, low baseline confidence).
5. **LLM payload recorder** — outbound payloads proving only `pid`s are sent (AT-LLM-01 visualized).
6. **Eval runner** — run golden set, show report.
7. **Role switcher** — impersonate demo users to check RBAC visually.
8. **Audit viewer** — recent audit rows.
9. **Feature flags** — read-only view of enabled features + `/api/v1/meta`.
Console code lives only in `frontend/src/console/` and `api/dev_routes.py`; it MUST NOT be imported by product code.

---

## 7. Git, GitHub repository and first release

### 7.1 Human decisions needed first (ask; do not choose)
GitHub owner/org, repository name, visibility (**default: private**), license (**default: none until decided**; IP stays with the team per the competition rules), whether GitHub Actions may be used, branch-protection preferences. Add unanswered ones to `docs/QUESTIONS.md`.

### 7.2 Conventions
Trunk-based: `main` always green. Short-lived branches `feat/<module>-<topic>`, `fix/<topic>`, `m<N>-<topic>` for milestones. PRs required (even solo) with CI green; squash merge. Conventional Commits (`feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`). SemVer: `0.y.z` until the first stable release. Single source of truth: root `VERSION` file; a script syncs `backend/pyproject.toml` and `frontend/package.json`; CI fails if they differ. `CHANGELOG.md` in Keep-a-Changelog style.
`.gitignore` MUST cover: `.env*` (except `.env.example`), `node_modules`, `__pycache__`, `.venv`, build outputs, `data/real/`, notebook outputs, local DB volumes, `*.pem`/keys.

### 7.3 Create the repository (after GATE 0 approval; requires a human-authenticated GitHub CLI)
Check `gh auth status` first. If not authenticated or any value is unknown, **print the commands for the human and stop**; never ask for or store tokens.
```bash
git init -b main
git add -A
git commit -m "chore: initial scaffold (M0)"
gh repo create <OWNER>/<REPO> --private --source=. --remote=origin --push \
  --description "Persian HR assistant: cited Q&A and early-warning alerts (prototype)"
```
Then (human) optionally enable branch protection on `main` requiring CI.

### 7.4 First version `v0.1.0` (only after GATE 3 and all tests green)
```bash
make release VERSION=0.1.0        # syncs version files, moves CHANGELOG "Unreleased" → 0.1.0, runs full test suite first
git add -A
git commit -m "chore(release): v0.1.0"
git tag -a v0.1.0 -m "v0.1.0: prototype (F1 cited Q&A, F2 alerts, alerts view)"
git push origin main --follow-tags
gh release create v0.1.0 --title "v0.1.0: prototype" --notes-file docs/release-notes/v0.1.0.md
```
Release checklist: all ATs green · e2e green · `make eval` report attached · CHANGELOG and release notes written · no real data anywhere · QUESTIONS.md reviewed · README run instructions verified on a clean checkout. After tagging, only fixes go to `v0.1.x`; features start from `v0.2.0` using §2.3.

---

## 8. Where this slots into BUILD-SPEC milestones
| Milestone | Add |
|---|---|
| **M0** | Standard layout (§1), tooling + pre-commit (§4), feature registry + `_template` + flags + `/api/v1/meta` (§2), Makefile targets, `docker-compose.test.yml`, CI workflow (§5.4), `architecture.md` skeleton. **After GATE 0 approval + human answers (§7.1): create the GitHub repo (§7.3).** |
| **M1** | `Clock`, fake LLM provider with payload recording, seed/reset, deterministic fixtures, `synthetic: true` guard, `/dev/*` guard + AT-ENV-01 |
| **M2–M4** | Build inside `features/qa` and `features/alerts` following §1 rules; contract tests for each port |
| **M5** | Product UI states/design tokens (§6.1); Test Console screens 1–9 (§6.2) |
| **M6** | Graphs inside each feature's `graph.py` |
| **M7** | e2e in CI, README + runbook + `architecture.md` complete, release scripts. **After GATE 3: first version `v0.1.0` (§7.4).** |

## 9. Must not
Do not create the GitHub repo, push, or tag without the human decisions in §7.1 and gate approval. Do not hand-edit generated API types. Do not enable `/dev/*` in `pilot`. Do not put real data in fixtures. Do not break the dependency rules to save time; write an ADR instead.
