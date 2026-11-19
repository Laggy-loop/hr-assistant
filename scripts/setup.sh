#!/usr/bin/env bash
# Install backend (uv) and frontend (npm) dependencies.
set -euo pipefail

# PATH fallbacks for freshly installed tools (Docker Desktop / Chocolatey shims)
export PATH="$PATH:/c/Program Files/Docker/Docker/resources/bin:/c/ProgramData/chocolatey/bin"

echo "== backend: uv sync =="
uv sync --all-extras

echo "== frontend: npm install =="
(cd frontend && npm install)

echo "== setup done =="
echo "next: make dev   (docker compose up)   |   make test   (pytest)"
