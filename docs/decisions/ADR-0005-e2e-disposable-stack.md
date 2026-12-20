# ADR-0005 — End-to-end tests: a disposable deterministic stack, on every PR

- **Status:** Accepted (M7, 2026-12-20)
- Decides the PLATFORM-STANDARDS §5.4 "e2e on PR or nightly (ADR)" point and
  realises §5.2 (`infra/docker-compose.test.yml`).

## Context
BUILD-SPEC §14 M7 requires AT-DEMO-01 as a Playwright test and PLATFORM-STANDARDS
§5.4 leaves "PR or nightly" open. CI had no browser tests, and the F2 demo path
(`/dev/seed`, `POST /alerts/recompute`) could not run in a container: the synthetic
data was read from a working-directory-relative path that does not exist in the api
image.

## Decision
1. **On every PR** (and push to `main`), not nightly. The story takes ~20 s on a
   disposable stack; a broken demo path must block the merge of the change that
   broke it. A nightly schedule would find it a day late with no culprit commit.
2. **A disposable stack** (`infra/docker-compose.test.yml`, project
   `hr-assistant-e2e`): Postgres+pgvector on tmpfs, the api migrated to head inside
   the container, the built frontend behind nginx, its own container names and no
   shared ports or volumes. Nothing touches the dev stack.
3. **Deterministic by construction**: `LLM_PROVIDER=fake` with a JSON script
   (`e2e/llm-script.json`, `LLM_FAKE_SCRIPT`) and `EMBED_PROVIDER=mock`. No API key,
   no model download, no network beyond image pulls. The script only feeds the fake
   provider — a test double; no product code reads it.
4. **The demo and the test share one data path**: `POST /dev/reset` seeds people,
   demo accounts, the golden set and the policy corpus at v1; `scripts/demo_seed.py`
   (behind `make demo`) and the spec's `beforeAll` both call it.
5. `E2E_BASE_URL` points the same specs at a running stack (real model) and
   `E2E_BROWSER_CHANNEL` uses an installed browser where cdn.playwright.dev answers
   403 "not available in your location".

## Why a scripted fake provider
The bare fake provider answers `{"status": "mock"}` to every structured call, so the
"answered with a citation" path could not run without a live model. The script keys
canned JSON by question and call kind; `"$echo"` restates the retrieved chunk that
best matches the question. The answer is grounded by construction while the product's
own verification layers (scope → gate → claims → judge → numbers) stay in charge —
the e2e exercises the product, not the double.

## Consequences
- CI gains an `e2e` job (docker compose on the runner, Playwright report uploaded on
  failure). The first CI build of both Docker images happens here.
- `make test-e2e` needs Docker, uv and Node on the host; browsers live under
  `PLAYWRIGHT_BROWSERS_PATH` when set.
- The same isolation applies to the backend suite: `make test` runs the
  integration tests on their own database `hr_test` on the dev Postgres, recreated
  empty before every run (`scripts/ensure_db.py --recreate`; it refuses to drop
  `hr_assistant`). A test run therefore never wipes the dev stack's knowledge base
  nor mixes its mock vectors into it, and never depends on what an earlier run
  left behind — the class of failure that made the suite pass in CI and fail
  locally three times during M7.
- What the e2e proves is limited to the scripted behaviour of the fake model; answer
  QUALITY stays with `make eval` and `make llm-smoke` against the real model.
