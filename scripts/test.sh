#!/usr/bin/env bash
# Full backend test suite = unit + integration + contract (§5.3).
set -euo pipefail
uv run --project backend pytest backend/tests
