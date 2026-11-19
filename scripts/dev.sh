#!/usr/bin/env bash
# Start the full stack with Docker Compose (api + frontend + postgres/pgvector), detached.
set -euo pipefail

export PATH="$PATH:/c/Program Files/Docker/Docker/resources/bin:/c/ProgramData/chocolatey/bin"

if ! docker info >/dev/null 2>&1; then
  echo "ERROR: Docker engine is not running." >&2
  echo "Start Docker Desktop, wait until it is fully up (docker version works), then retry." >&2
  exit 1
fi

echo "== docker compose up --build -d =="
docker compose -f infra/docker-compose.yml up --build -d

echo "== services =="
docker compose -f infra/docker-compose.yml ps

cat <<'EOF'

== stack is up ==
  API       http://localhost:8000   (docs: /docs, health: /health)
  Frontend  http://localhost:5173   (RTL, Persian)
  Postgres  localhost:5432          (local-dev creds from .env / compose defaults)

stop with: make down
EOF
