# HR Assistant (prototype)

Persian-language HR assistant for organizations with "invisible" workforce (contract, field, flex staff). Two core features:

- **F1 — cited Q&A** over versioned policy documents: answers HR questions (leave, insurance, benefits) with a verified citation, or says «نمی‌دانم» and escalates.
- **F2 — early-warning alerts** for attrition/burnout: per-person baselines (robust statistics), explainable alerts — evidence, never verdicts.

Prototype scope: F1 + F2 + a minimal alerts view. See [docs/BUILD-SPEC.md](docs/BUILD-SPEC.md) (implementation spec, requirement IDs, milestones, acceptance tests) and [docs/PRD-hr-assistant-fa.md](docs/PRD-hr-assistant-fa.md) (product intent, Persian).

## Quick start

Prerequisites: **Docker Desktop** (WSL2 backend), **GNU make** (via Chocolatey on Windows), **uv**, **Node.js 20+**.

```bash
make setup   # uv sync (backend deps) + npm install (frontend deps)
make dev     # docker compose up: api + frontend + postgres(pgvector)
make test    # backend pytest suite (unit tests use mock embeddings)
make eval    # F1 retrieval eval (AT-F1-01) with real e5 embeddings — needs make dev
make demo    # guided demo script (from M7)
```

After `make dev`:

| Service | URL |
|---|---|
| API (FastAPI) | http://localhost:8000 (docs at /docs) |
| Frontend (Vite) | http://localhost:5173 (RTL, Persian) |
| PostgreSQL + pgvector | localhost:5432 (local-dev credentials only, see .env.example) |

Health check: `curl http://localhost:8000/health` → `{"status":"ok",...}`

## Repository layout

```
backend/           FastAPI app, DB layer (M1), RAG pipeline (M2-M3), signals engine (M4), LLM adapter + graphs (M6)
frontend/          React + TypeScript + Vite + Tailwind, RTL, all Persian strings in src/i18n/fa.ts
infra/             docker-compose.yml (api, frontend, postgres+pgvector), Dockerfiles
config/            YAML config; every numeric value is DEMO_DEFAULT (not validated; calibrate in pilot)
data/synthetic/    Seeded synthetic data generator (M1): people, timelines, policy docx, minutes, golden set
eval/              Golden set + eval scripts (M2)
docs/              BUILD-SPEC, PRD (fa), QUESTIONS (open decisions — agents never resolve), decisions/ (ADRs)
hr-domain-knowledge/  Persian HR domain pack (seed corpus material for F1)
scripts/           Shell scripts behind the Makefile targets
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

Persian text lives **only** in `frontend/src/i18n/fa.ts` and `backend/i18n/fa.py`. Code, comments, commits: English.

## Development notes (Windows)

- Git Bash is the intended shell; Makefile delegates to `scripts/*.sh` (bash).
- If Docker Desktop was just installed, start it once and wait for the engine (`docker version`) before `make dev`.
- Python >= 3.12 is managed by uv (`uv python install 3.12` happens automatically on sync if needed).
