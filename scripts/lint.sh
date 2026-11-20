#!/usr/bin/env bash
# Lint + format check + import boundaries (CI parity, §5.4).
set -euo pipefail
echo "== ruff check =="
uv run --project backend ruff check backend data eval scripts
echo "== ruff format check =="
uv run --project backend ruff format --check backend/src backend/tests data eval scripts
echo "== import boundaries =="
uv run --project backend lint-imports --config .importlinter
echo "== lint done =="
