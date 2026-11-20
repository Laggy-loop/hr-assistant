#!/usr/bin/env bash
# Dev-only: rebuild schema via Alembic (down to base, up to head) + reseed people.
# Destructive on the dev DB (synthetic data only). Requires the compose DB up.
set -euo pipefail
uv run --project backend alembic -c backend/alembic.ini downgrade base
uv run --project backend alembic -c backend/alembic.ini upgrade head
uv run --project backend python -m hr_assistant.platform.db.seed
echo "== reset done =="
