# Runbook — running, testing and demoing the prototype

Everything here runs on **synthetic data only**. Thresholds and weights are
`DEMO_DEFAULT` config values, never validated results.

## Prerequisites

Docker Desktop (+ WSL2), GNU make, Git Bash (Windows), Node 20+, uv.
On Windows, `make`/`docker` may need PATH fallbacks — the scripts add them.

## Two ways to run the stack

| Mode | Command | What runs where | Use when |
|---|---|---|---|
| Full compose | `make dev` | api + frontend (nginx) + postgres, all in Docker | the machine can spare ~3 GB for the e5 embedding model inside the VM |
| Host API | `make dev-host` | postgres + frontend in Docker, FastAPI on the host via uvicorn | Docker memory is capped (e.g. `.wslconfig` `memory=2GB`) |
| Disposable | `make demo` / `make test-e2e` | `infra/docker-compose.test.yml`: tmpfs postgres, fake LLM, mock embeddings on **:4173** | a demo or a test run without an API key or the e5 download |

Both dev modes serve the same URLs: frontend http://localhost:5173, API
http://localhost:8000 (`/docs`, `/health`), postgres localhost:5432.

The LLM comes from `.env` (copy `.env.example`). Without a key the app still
starts in dev/test with the `fake` provider; outside those environments an empty
`LLM_PROVIDER` is a deliberate startup error.

## Log in

Demo test accounts (dev/test/demo only, seeded at startup; password for all
**تست**): `کاربر` (employee) · `مدیر` (manager) · `منابع انسانی` (HR) ·
`مدیرعامل` (CEO). The login page lists them. After a frontend rebuild hard-refresh
(Ctrl+F5) — index.html is cached by the browser.

## Daily loop

```bash
make setup      # uv sync + npm install (frontend) + npm ci (e2e)
make dev        # or: make dev-host
make test       # unit + integration + contract + data (fake LLM, mock embeddings)
make test-e2e   # Playwright AT-DEMO-01 on the disposable stack (needs Docker)
make eval       # AT-F1-01 retrieval eval with REAL e5 embeddings (needs the dev stack)
make lint       # ruff check + format check + import boundaries
make typecheck  # mypy
make down       # stop the dev stack (data volume persists)
```

After a VERSION or dependency change, rebuild: `docker compose -f
infra/docker-compose.yml up -d --build` and check the image's creation time.

`make test` never touches the dev stack's database: the integration tests run
against their own database `hr_test` on the same Postgres, recreated empty before
every run — like CI, so nothing an earlier run left behind can leak in. Override
with `TEST_DATABASE_URL`. (`pytest` run by hand defaults to the same database
through `backend/tests/conftest.py`.)

`make dev-host` runs no api container: it stops one left by `make dev` and starts
the frontend with `--no-deps`, because the container publishes :8000 — the port
the host uvicorn needs.

## Demo data

```bash
make demo                 # seeds + computes alerts, then points at docs/DEMO-fa.md
make seed                 # people only (python -m hr_assistant.platform.db.seed)
make reset                # DEV ONLY: alembic down→up + seed (destructive, synthetic data)
uv run --project backend python -m data.synthetic.generate    # regenerate the corpus
```

`make demo` reuses a stack already listening on :5173 (only its run data is
re-seeded — `POST /dev/reset`), otherwise it starts the disposable stack.
`DEMO_STACK=disposable make demo` starts the disposable stack on :4173 even while
a dev stack is up, for a demo that must not depend on the model (no key, or the
account out of credit). The
walkthrough is [docs/DEMO-fa.md](DEMO-fa.md); the same seven beats run unattended
with `make test-e2e`. The reset also empties the knowledge base and loads the
policies at v1, so run `make demo` **after** `make eval`, never in between an
eval and reading its results.

`POST /dev/seed` and `POST /dev/reset` build the whole demo dataset through the
API: demo people, demo accounts, the golden set and — while the knowledge base is
empty — the policy corpus at v1. The api container reads the corpus from two
read-only mounts (`data/synthetic`, `eval/golden_f1.jsonl`); generate it first.

## End-to-end tests

```bash
make test-e2e                                       # disposable stack on :4173
E2E_BASE_URL=http://localhost:5173 make test-e2e    # a running stack (its data is RESET)
E2E_BROWSER_CHANNEL=chrome make test-e2e            # installed browser, no download
PLAYWRIGHT_BROWSERS_PATH=D:\pw-cache make test-e2e  # keep browsers off the system drive
```

- `cdn.playwright.dev` answers 403 "not available in your location" in some
  regions — that is what `E2E_BROWSER_CHANNEL` is for (CI uses the downloaded one).
- The specs reset the target's run data. Never point them at a pilot stack (the
  `/dev/*` routes do not exist there, so they fail early).
- Reports: `e2e/playwright-report/` (HTML) and traces of failed tests under
  `e2e/test-results/`. CI uploads both when the job fails.

## Demo-mode troubleshooting (SRS v0.2.2 §11)

- **Model not answering / red dot** — `curl localhost:8000/api/v1/health/llm`
  (`?probe=1` forces a fresh probe), `make llm-models` (lists the relay's models,
  proves key + base URL), `make llm-smoke` (one real chat call). Logs by
  `request_id`; typed 502/503/504 problems mean the provider, not the app.
- **Every answer is «نمی‌دانم»** — on the disposable stack that is expected outside
  the two scripted questions (`e2e/llm-script.json`); on a real-model stack check
  the scope/retrieval-gate reasons in the response `meta.reason` and the trace in
  the console's F1 inspector.
- **Retrieval refuses with "mixed embed_model"** — chunks were embedded by two
  different providers (e.g. mock during a test run, then e5). Every chunk now
  records the model that embedded it; chunks ingested before this change all say
  `unknown`, so after upgrading re-seed once: `make demo` (or `POST /dev/reset`)
  with ONE provider.
- **A question is refused with reason `person_name`** — it contained a colleague's
  display name; names never reach the model. Ask without the name.
- **`/dev/seed` answers 503 "synthetic data not generated"** — run the generator;
  the container only mounts what exists on the host.
- **Docker Hub blocked (403)** — pre-pull via a mirror (`docker pull
  docker.1ms.run/library/<img>` then `docker tag`); images already present locally
  are reused.
- **"The paging file is too small" / Docker Desktop crashes** — RAM pressure; with
  `.wslconfig` capping WSL2, restart Docker and `docker start hr-postgres
  hr-frontend` (the host API needs no restart). A nearly-full system drive makes
  this worse: prune `docker builder prune`, and move Docker's disk image to
  another drive in Docker Desktop → Settings → Resources.
- **`exec format error` on a freshly pulled image** — corrupt layers on low memory;
  swap the base variant or restart the engine.
- **Stale API on :8000 after a restart** — an older host uvicorn still owns the
  port: `netstat -ano | grep :8000`, then `taskkill //F //PID <pid>`.

## Environment variables

Copy `.env.example` → `.env` and fill: LLM provider (`LLM_PROVIDER`,
`OPENAI_COMPAT_BASE_URL`, `OPENAI_COMPAT_API_KEY`, `OPENAI_COMPAT_MODEL` — or
`ANTHROPIC_*`), `PID_SECRET` (rotate for anything beyond the synthetic demo),
`DATABASE_URL`, `JWT_SECRET` (mandatory in pilot). `LLM_FAKE_SCRIPT` is only for
the disposable stack; `TEST_DATABASE_URL` points the test suite at another
database than `hr_test`. Never commit `.env`; keys never go into chat or code.

## Releases

1. Write `docs/release-notes/v<VERSION>.md`; keep the CHANGELOG `Unreleased`
   section current.
2. `make release VERSION=<x.y.z>` — refuses on a dirty tree, off `main`, behind
   `origin/main`, an existing tag or missing notes; syncs the version files,
   renames the CHANGELOG section, runs the full suite, commits, tags and pushes.
3. `gh release create v<VERSION> --title v<VERSION> --notes-file
   docs/release-notes/v<VERSION>.md`.
