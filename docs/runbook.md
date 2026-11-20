# Runbook — running the prototype

## Prerequisites

Docker Desktop (+ WSL2), GNU make, Git Bash (Windows), Node 20+, uv.
On Windows, `make`/`docker` may need PATH fallbacks — the scripts add them.

## Daily loop

```bash
make setup    # uv sync (backend) + npm install (frontend)
make dev      # compose up: api :8000, frontend :5173, postgres :5432
make test     # unit + integration + contract (mock embeddings, fake LLM)
make eval     # AT-F1-01 retrieval eval with REAL e5 embeddings (needs dev up)
make down     # stop the stack (data volume persists)
```

## Demo

```bash
uv run --project backend python eval/demo_f1.py   # GATE 1 demo (needs .env LLM config)
```
The demo is self-seeding: migrations to head + demo people + corpus at v1, then
policy answer / unknown+escalation / version switch / personal answers.

## Data

```bash
uv run --project backend python -m data.synthetic.generate   # regenerate synthetic corpus
make seed     # (re)seed demo people from data/synthetic/generated/people.json
make reset    # DEV ONLY: alembic down→up + seed (destructive, synthetic data)
```

## Code quality gates (CI parity)

```bash
make lint        # ruff check + format check + import boundaries
make typecheck   # mypy over hr_assistant
make format      # ruff format + autofix
```

Pre-commit runs the same checks per commit: `uv run --project backend pre-commit install`? —
pre-commit itself runs at the repo root: `pre-commit install` (needs pre-commit installed).

## Environment variables

Copy `.env.example` → `.env` and fill: LLM provider (`LLM_PROVIDER`,
`OPENAI_COMPAT_BASE_URL`, `OPENAI_COMPAT_API_KEY`, `OPENAI_COMPAT_MODEL` — or
`ANTHROPIC_*`), `PID_SECRET` (rotate for anything beyond the synthetic demo),
`DATABASE_URL`. Never commit `.env`; keys never go into chat or code.

## Troubleshooting (this machine)

- Docker Hub blocked (403) → pre-pull via mirrors: `docker pull docker.arvancloud.ir/<img>`
  then `docker tag`. See memory/ADR notes; mirrors arvancloud/1ms.run verified.
- "The paging file is too small" spawning docker plugins → RAM pressure; the repo's
  `~/.wslconfig` caps WSL2 at 2GB — restart Docker after changing it.
- `exec format error` on a freshly pulled image → corrupt layers on low memory; swap
  the base variant (we use node:22-alpine) or restart the engine.
- e5 model (~2.2GB) downloads on first eval into `.cache/` (HR_CACHE_DIR, default
  repo root, kept off the nearly-full C: drive).
