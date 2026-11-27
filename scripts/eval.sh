#!/usr/bin/env bash
# F1/F2 eval suites. AT-F1-01 retrieval eval (real embeddings, needs compose DB).
set -euo pipefail
export PATH="$PATH:/c/Program Files/Docker/Docker/resources/bin:/c/ProgramData/chocolatey/bin"

if ! docker info >/dev/null 2>&1; then
  echo "ERROR: Docker engine is not running — the retrieval eval needs the compose Postgres." >&2
  echo "Run 'make dev' first (or start Docker Desktop), then retry." >&2
  exit 1
fi

echo "== F1 retrieval eval (AT-F1-01) =="
uv run --project backend python eval/eval_f1_retrieval.py

echo "== Alpha golden-set eval (SRS 6.4) =="
uv run --project backend python eval/eval_f1_alpha.py
