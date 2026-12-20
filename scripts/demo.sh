#!/usr/bin/env bash
# Guided demo (BUILD-SPEC §14 M7 / AT-DEMO-01, PLATFORM-STANDARDS §5.3): a
# stack with the seeded demo dataset, plus the script to present it
# (docs/DEMO-fa.md — the same seven beats that `make test-e2e` automates).
#
#   make demo
#
# Which stack:
# - one already listening on http://localhost:5173 (make dev, or make dev-host
#   with the REAL model from .env) is reused — only its run data is re-seeded;
# - otherwise the disposable deterministic stack starts
#   (infra/docker-compose.test.yml: scripted fake LLM, mock embeddings, no API
#   key) on http://localhost:4173.
#
#   DEMO_STACK=disposable make demo
#
# forces the deterministic stack even while a dev stack is up (e.g. the real
# model is unreachable or out of credit): the demo needs no model, the dev
# stack is left untouched on :5173.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PATH:/c/Program Files/Docker/Docker/resources/bin:/c/ProgramData/chocolatey/bin"

COMPOSE_FILE="infra/docker-compose.test.yml"
READY_TIMEOUT_S="${E2E_READY_TIMEOUT_S:-180}"

if [ ! -f data/synthetic/generated/meta.json ]; then
  echo "== generating synthetic data =="
  uv run --project backend python -m data.synthetic.generate
fi

wait_ready() { # $1 = base url
  local elapsed=0
  until curl -fsS "$1/health" >/dev/null 2>&1; do
    if [ "$elapsed" -ge "$READY_TIMEOUT_S" ]; then
      echo "ERROR: the stack at $1 did not become ready. Last logs:" >&2
      docker compose -f "$COMPOSE_FILE" logs --tail=60 api postgres >&2 || true
      exit 1
    fi
    sleep 3
    elapsed=$((elapsed + 3))
  done
}

if [ "${DEMO_STACK:-}" != "disposable" ] && curl -fsS http://localhost:5173/health >/dev/null 2>&1; then
  BASE_URL="http://localhost:5173"
  echo "== reusing the running stack at ${BASE_URL} (its run data is reset) =="
else
  if ! docker info >/dev/null 2>&1; then
    echo "ERROR: Docker engine is not running." >&2
    echo "Start Docker Desktop, or bring a stack up first (make dev / make dev-host)." >&2
    exit 1
  fi
  BASE_URL="http://localhost:${E2E_FRONTEND_PORT:-4173}"
  echo "== starting the disposable deterministic stack (scripted fake LLM) at ${BASE_URL} =="
  docker compose -f "$COMPOSE_FILE" up -d --build
  wait_ready "$BASE_URL"
fi

uv run --project backend python scripts/demo_seed.py --base-url "$BASE_URL"

cat <<'MSG'

== demo ready ==
  open       : the URL above
  walkthrough: docs/DEMO-fa.md (Persian, the same 7 beats as `make test-e2e`)
  log in with: the demo accounts listed on the login page
  stop       : docker compose -f infra/docker-compose.test.yml down -v   (disposable stack)
               make down                                                 (dev stack)
MSG
