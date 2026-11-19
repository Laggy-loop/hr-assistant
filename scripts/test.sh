#!/usr/bin/env bash
# Run the backend test suite. M0: smoke tests only (no DB required).
set -euo pipefail

uv run pytest
