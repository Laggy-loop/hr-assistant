#!/usr/bin/env bash
# Stop and remove the compose stack (data volume persists unless -v is added).
set -euo pipefail

export PATH="$PATH:/c/Program Files/Docker/Docker/resources/bin:/c/ProgramData/chocolatey/bin"

docker compose -f infra/docker-compose.yml down
echo "== stack stopped =="
