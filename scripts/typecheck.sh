#!/usr/bin/env bash
# mypy over the hr_assistant package (config: backend/pyproject.toml).
set -euo pipefail
cd backend && uv run mypy
