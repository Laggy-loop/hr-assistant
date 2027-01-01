# HR Assistant (prototype)

Persian-language HR assistant for organizations with "invisible" workforce (contract, field, flex staff). Two core features:

- **F1 — cited Q&A** over versioned policy documents: answers HR questions (leave, insurance, benefits) with a verified citation, or says «نمی‌دانم» and escalates.
- **F2 — early-warning alerts** for attrition/burnout: per-person baselines (robust statistics), explainable alerts — evidence, never verdicts.

Prototype scope: F1 + F2 + a minimal alerts view. See [docs/BUILD-SPEC.md](docs/BUILD-SPEC.md) (implementation spec, requirement IDs, milestones, acceptance tests) and [docs/PRD-hr-assistant-fa.md](docs/PRD-hr-assistant-fa.md) (product intent, Persian).

## Quick start

Prerequisites: **Docker Desktop** (WSL2 backend), **GNU make** (via Chocolatey on Windows), **uv**, **Node.js 20+**.

```bash
make setup     # uv sync (backend) + npm install (frontend) + npm ci (e2e)
make dev       # compose up: api + frontend + postgres(pgvector)
make test      # unit + integration + contract + data, on their own database (fake LLM, mock embeddings)
make test-e2e  # Playwright AT-DEMO-01 on a disposable fake-LLM stack (no API key)
make demo      # a seeded demo stack + docs/DEMO-fa.md (7-beat walkthrough)
make eval      # AT-F1-01 retrieval eval with real e5 embeddings — needs make dev
make lint      # ruff + format + import boundaries
make typecheck
make seed      # (re)seed demo people | make reset (dev-only rebuild)
```

After `make dev`:

| Service | URL |
|---|---|
| API (FastAPI) | http://localhost:8000 (docs at /docs) |
| Frontend (nginx) | http://localhost:5173 (RTL, Persian) |
| PostgreSQL + pgvector | localhost:5432 (local-dev credentials only, see .env.example) |

Health check: `curl http://localhost:8000/health` → `{"status":"ok",...}`

Log in with the demo test accounts (dev/test/demo; password for all **تست**): `کاربر` (employee) · `مدیر` (manager) · `منابع انسانی` (HR) · `مدیرعامل` (CEO).

On a machine that cannot give the e5 model enough memory inside Docker, run the api on the host instead: `make dev-host` (same URLs). Details: [docs/runbook.md](docs/runbook.md).

## Demo

```bash
make demo      # reuses a running stack (real model from .env) or starts a
               # deterministic fake-LLM stack on http://localhost:4173
DEMO_STACK=disposable make demo   # the deterministic stack even next to a running one
```

Then present [docs/DEMO-fa.md](docs/DEMO-fa.md) (Persian): notice → cited answer → «نمی‌دانم» + HR list → HR uploads v2 → signals → manager's alerts view → roles → employee transparency. The same story runs unattended: `make test-e2e`.

## Repository layout

```
backend/
  migrations/            Alembic (forward-only)
  src/hr_assistant/
    core/                settings, errors, logging, Clock, ids/pseudonymization, Persian text util, i18n
    platform/            db, LLM adapter (+ fake/anthropic/openai_compat), feature registry, events
    features/
      qa/                F1: domain (fusion + citation verify), ports, service, graph, adapters, api, schemas, public
      alerts/            F2: signal sources, minutes parser, baselines/deviations, tiering, graph, api
      _template/         skeleton for new features (§2.3)
    api/                 app factory (feature mounting under /api/v1), meta, guarded /dev/*
    main.py
  tests/                 unit/ integration/ contract/
frontend/
  src/app/               shell, entry; role-gated routes (chat, alerts, my data, console)
  src/shared/            typed API client (generated from openapi.json), i18n/fa.ts, rtl/jalali.ts, ui
  src/features/          chat/, alerts/, notice/ (notice modal + my data categories), auth/
  src/console/           Admin / Test Console (dev/test/demo only, §6.2)
e2e/                     Playwright (AT-DEMO-01): config, specs, llm-script.json for the fake LLM
infra/                   docker-compose.yml (dev), docker-compose.test.yml (disposable e2e/demo), Dockerfiles
config/                  app.yaml, signals.yaml, retrieval.yaml, flags.yaml (all DEMO_DEFAULT)
data/synthetic/          seeded synthetic generator: people, frozen timelines (meta.json), policy docx, minutes
eval/                    golden set, eval scripts, demo_f1
docs/                    BUILD-SPEC, PLATFORM-STANDARDS, PRD (fa), QUESTIONS, DEMO-fa, runbook, decisions/ (ADRs)
hr-domain-knowledge/     Persian HR domain pack (seed corpus material for F1)
scripts/                 shell scripts behind the Makefile targets (+ demo_seed.py, release_changelog.py)
.github/workflows/       CI (lint, typecheck, boundaries, tests, frontend build, e2e, consistency)
```

## Hard rules (from AGENTS.md — read it first)

1. **No real data, ever** — synthetic only; no real employee/company names anywhere.
2. **Never invent numbers** — thresholds/weights are `DEMO_DEFAULT` config values, never presented as validated.
3. **Open decisions (⏳ / QUESTIONS.md) are not ours to resolve** — stub + flag off + log, move on.
4. **No automated consequential decisions** — alerts list evidence vs. the person's own baseline; no verdicts.
5. **F1 citations must exist** in retrieved chunks; otherwise «نمی‌دانم» + escalation. Never fabricate.
6. **LLM only through the adapter** (`backend/agents/llm.py`), people pseudonymized before any LLM call.
7. **Hybrid transparency** — employees see the notice + their data categories; alert details are manager/HR/CEO only.
8. Deviations from spec → short ADR in `docs/decisions/`.

Persian text lives **only** in `frontend/src/shared/i18n/fa.ts` and `backend/src/hr_assistant/core/i18n/fa.py`. Code, comments, commits: English.

## Development notes (Windows)

- Git Bash is the intended shell; Makefile delegates to `scripts/*.sh` (bash).
- If Docker Desktop was just installed, start it once and wait for the engine (`docker version`) before `make dev`.
- Python >= 3.12 is managed by uv (`uv python install 3.12` happens automatically on sync if needed).
