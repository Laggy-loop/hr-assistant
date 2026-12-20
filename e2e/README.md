# e2e — Playwright end-to-end tests (synthetic: true)

Everything in this folder runs against **synthetic** seeded data only — no real
questions, names or documents may ever appear here.

## What is here

| File | Purpose |
|---|---|
| `tests/at-demo-01.spec.ts` | AT-DEMO-01 (BUILD-SPEC §14) as one serial story: notice → cited answer → «نمی‌دانم» + HR list → HR uploads v2 → recompute → manager's alerts view → roles/audit → no name reaches the model |
| `llm-script.json` | Scripted replies for the deterministic fake LLM (`LLM_FAKE_SCRIPT`) of the disposable stack |
| `playwright.config.ts` | One Chromium project, serial, no retries; base URL from `E2E_BASE_URL` (default `http://localhost:4173`) |

## Running

```bash
make test-e2e                                       # disposable stack (infra/docker-compose.test.yml)
E2E_BASE_URL=http://localhost:5173 make test-e2e    # against a running stack — its run data is RESET
E2E_BROWSER_CHANNEL=chrome make test-e2e            # installed browser (cdn.playwright.dev is 403-blocked in some regions)
```

The specs never start a stack themselves and always begin with `POST /dev/reset`,
so a rerun starts from the seeded demo dataset. Never point them at a pilot stack
(the `/dev/*` routes do not exist there).

## The fake LLM script

The bare fake provider answers `{"status": "mock"}` to every structured call, which
cannot exercise the "answered with a citation" path. `llm-script.json` keys canned
JSON by question and call kind (scope / answer / judge / explanation); an answer of
`"$echo"` restates the context chunk that best matches the question. The product's
own verification layers stay in charge — the test exercises the product, not the
double. Any other question falls back to the defaults (in scope, unknown).

## Layout notes

- `package-lock.json` is a dependency lockfile, not a fixture; `scripts/check_synthetic.py`
  skips it by name. Every other tracked file here must carry a synthetic marker.
- `node_modules/`, `test-results/` and `playwright-report/` are ignored (`.gitignore`).
