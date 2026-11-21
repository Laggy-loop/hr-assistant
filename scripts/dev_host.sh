#!/usr/bin/env bash
# HOST-API mode (memory-constrained machines): postgres+frontend in compose,
# the FastAPI api runs on the HOST (uvicorn) so fastembed loads the e5 model
# with the host's RAM. Frontend nginx proxies /api -> host.docker.internal:8000.
set -euo pipefail
export PATH="$PATH:/c/Program Files/Docker/Docker/resources/bin:/c/ProgramData/chocolatey/bin"

if ! docker info >/dev/null 2>&1; then
  echo "ERROR: Docker engine is not running." >&2
  exit 1
fi

API_UPSTREAM=host.docker.internal:8000 docker compose -f infra/docker-compose.yml up -d postgres frontend --wait
echo "stack: postgres + frontend up (nginx proxies /api -> host api)"

echo "starting api on the host (uvicorn)..."
uv run --project backend uvicorn hr_assistant.main:app --host 0.0.0.0 --port 8000 &
API_PID=$!
sleep 8
curl -s http://localhost:8000/health && echo " <- api healthy"

cat <<'MSG'

== HOST-API MODE RUNNING ==
  Frontend : http://localhost:5173   (nginx proxies /api -> host api)
  API docs : http://localhost:8000/docs
  stop     : Ctrl+C (uvicorn), then make down
MSG
wait $API_PID
