# Makefile — logic lives in scripts/*.sh (works wherever make + bash exist).
# Targets per PLATFORM-STANDARDS §5.3 and BUILD-SPEC §14.

.PHONY: setup dev dev-host down test test-unit test-integration test-contract test-e2e test-live eval seed reset demo lint typecheck format release llm-models llm-smoke

setup:
	bash scripts/setup.sh

dev:
	bash scripts/dev.sh

dev-host:
	bash scripts/dev_host.sh

down:
	bash scripts/down.sh

# one invocation; the integration tests get their own database (scripts/test.sh)
test:
	bash scripts/test.sh

test-unit:
	uv run --project backend pytest backend/tests/unit
	uv run --project backend pytest data/tests

test-integration:
	bash scripts/test.sh --integration-only

test-contract:
	uv run --project backend pytest backend/tests/contract

# e2e = Playwright AT-DEMO-01 on a disposable fake-LLM stack (no API key needed);
# E2E_BASE_URL=http://localhost:5173 make test-e2e  -> against a running stack
test-e2e:
	bash scripts/test_e2e.sh

test-live:
	bash scripts/test_live.sh

eval:
	bash scripts/eval.sh

seed:
	uv run --project backend python -m hr_assistant.platform.db.seed

reset:
	bash scripts/reset.sh

# A stack with the seeded demo dataset + the presenter script (docs/DEMO-fa.md)
demo:
	bash scripts/demo.sh

lint:
	bash scripts/lint.sh

typecheck:
	bash scripts/typecheck.sh

format:
	bash scripts/format.sh

# e.g. make release VERSION=0.2.4-alpha  (see scripts/release.sh for the guards)
release:
	bash scripts/release.sh $(VERSION)

llm-models:
	bash scripts/llm_models.sh

llm-smoke:
	bash scripts/llm_smoke.sh
