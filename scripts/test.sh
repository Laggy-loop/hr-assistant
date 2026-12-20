#!/usr/bin/env bash
# Full backend test suite = unit + integration + contract + data (§5.3).
#
#   bash scripts/test.sh                        # everything
#   bash scripts/test.sh --integration-only     # backend/tests/integration
#
# The integration tests get their OWN database on the local dev Postgres
# (hr_test, the name CI uses), recreated empty before every run: the dev
# stack's database holds real-embedded chunks and the seeded demo data, and a
# test run must neither wipe it nor mix mock vectors into it - nor depend on
# whatever an earlier run left behind. Override with TEST_DATABASE_URL.
set -euo pipefail
cd "$(dirname "$0")/.."

export DATABASE_URL="${TEST_DATABASE_URL:-postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_test}"
uv run --project backend python scripts/ensure_db.py "$DATABASE_URL" --recreate

if [ "${1:-}" = "--integration-only" ]; then
  uv run --project backend pytest backend/tests/integration
else
  uv run --project backend pytest backend/tests data/tests
fi
