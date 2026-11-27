#!/usr/bin/env bash
# SRS v0.2.2 §9 M6.1 acceptance: one real chat call against the configured
# provider (HY24 luna in local dev). PASS = non-empty reply; exit code 0.
#   make llm-smoke
# Uses the backend venv + .env; never echoes the API key or the prompt text.
set -euo pipefail
cd "$(dirname "$0")/.."
uv run --project backend python -m scripts.llm_cli smoke
