#!/usr/bin/env bash
# Install backend (uv), frontend (npm) and e2e (Playwright) dependencies.
set -euo pipefail

# PATH fallbacks for freshly installed tools (Docker Desktop / Chocolatey shims)
export PATH="$PATH:/c/Program Files/Docker/Docker/resources/bin:/c/ProgramData/chocolatey/bin"

echo "== backend: uv sync (project: backend) =="
uv sync --project backend --all-extras

echo "== frontend: npm install =="
(cd frontend && npm install)

echo "== e2e: npm ci (Playwright test runner; browsers are fetched by make test-e2e) =="
(cd e2e && npm ci)

echo "== setup done =="
echo "next: make dev | make demo | make test | make test-e2e | make lint"
