#!/usr/bin/env bash
set -euo pipefail
uv run --project backend ruff format backend/src backend/tests data eval scripts
uv run --project backend ruff check --fix backend data eval scripts
