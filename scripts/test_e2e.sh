#!/usr/bin/env bash
# Playwright e2e (BUILD-SPEC §14 M7 / AT-DEMO-01, PLATFORM-STANDARDS §5.3).
#
# Default: bring up the DISPOSABLE stack (infra/docker-compose.test.yml — fake
# LLM + mock embeddings, tmpfs Postgres, no API key, no e5 download), run the
# specs against it, and tear it down again:
#   make test-e2e
# Against a stack that is already running (its run data is RESET by the specs):
#   E2E_BASE_URL=http://localhost:5173 make test-e2e
# Where cdn.playwright.dev is blocked (403 "not available in your location"),
# drive an installed browser instead of downloading Chromium:
#   E2E_BROWSER_CHANNEL=chrome make test-e2e      # or msedge
# E2E_WITH_DEPS=1 also installs the browser's system packages (Linux CI).
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PATH:/c/Program Files/Docker/Docker/resources/bin:/c/ProgramData/chocolatey/bin"

COMPOSE_FILE="infra/docker-compose.test.yml"
READY_TIMEOUT_S="${E2E_READY_TIMEOUT_S:-180}"

# 1. The synthetic corpus must exist on the host: the api container mounts it
#    (people + signal timelines for recompute, policy docx for the v2 upload).
if [ ! -f data/synthetic/generated/meta.json ]; then
  echo "== generating synthetic data =="
  uv run --project backend python -m data.synthetic.generate
fi

# 2. e2e project dependencies + the headless Chromium shell. Browsers default
#    to %LOCALAPPDATA%\ms-playwright; set PLAYWRIGHT_BROWSERS_PATH to keep them
#    off a nearly-full system drive.
(cd e2e && { [ -d node_modules ] || npm ci; })
if [ -n "${E2E_BROWSER_CHANNEL:-}" ]; then
  echo "== using the installed browser (E2E_BROWSER_CHANNEL=${E2E_BROWSER_CHANNEL}) =="
else
  if [ -n "${E2E_WITH_DEPS:-}" ]; then
    (cd e2e && npx playwright install --with-deps --only-shell chromium)
  else
    (cd e2e && npx playwright install --only-shell chromium)
  fi
fi

if [ -n "${E2E_BASE_URL:-}" ]; then
  echo "== e2e against the running stack at ${E2E_BASE_URL} (its run data is reset) =="
  (cd e2e && npx playwright test)
  exit 0
fi

if ! docker info >/dev/null 2>&1; then
  echo "ERROR: Docker engine is not running." >&2
  echo "Start Docker Desktop and retry — or point E2E_BASE_URL at a running stack." >&2
  exit 1
fi

PORT="${E2E_FRONTEND_PORT:-4173}"
BASE="http://localhost:${PORT}"

cleanup() {
  echo "== stopping the disposable stack =="
  docker compose -f "$COMPOSE_FILE" down -v --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "== disposable stack up (fake LLM + mock embeddings): ${BASE} =="
docker compose -f "$COMPOSE_FILE" up -d --build

# 3. Wait until the api answers through the frontend proxy (migration + startup).
echo "== waiting for the api (up to ${READY_TIMEOUT_S}s) =="
elapsed=0
until curl -fsS "${BASE}/health" >/dev/null 2>&1; do
  if [ "$elapsed" -ge "$READY_TIMEOUT_S" ]; then
    echo "ERROR: the stack did not become ready. Last api logs:" >&2
    docker compose -f "$COMPOSE_FILE" logs --tail=60 api postgres >&2 || true
    exit 1
  fi
  sleep 3
  elapsed=$((elapsed + 3))
done
echo "   ready after ${elapsed}s"

# 4. The story itself.
(cd e2e && npx playwright test)
