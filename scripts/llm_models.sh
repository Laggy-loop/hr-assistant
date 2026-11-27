#!/usr/bin/env bash
# SRS v0.2.2 FR-LLM-03: list the models the configured provider exposes.
#   make llm-models
# Uses the backend venv; LLM_PROVIDER=openai_compat + base URL required
# (.env supplies them). Prints ids, one per line. Never prints the API key.
set -euo pipefail
cd "$(dirname "$0")/.."
uv run --project backend python -m scripts.llm_cli models
