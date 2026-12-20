# Architecture — HR assistant prototype

Read AGENTS.md → docs/BUILD-SPEC.md → docs/PLATFORM-STANDARDS.md first. This file
documents how the code is organised and how to extend it (§2.3 of PLATFORM-STANDARDS).

## Layers (dependency rules — enforced by import-linter in CI)

```
features → platform → core        (never the reverse; features never import each other)
```

- **core/** — pure building blocks: settings (env/.env), errors (problem-details),
  structured logging, injectable `Clock`, ids/pseudonymization (`core.ids`), Persian
  text normalizer (`core.persian_text`), server-side Persian strings (`core.i18n`).
- **platform/** — shared infrastructure: DB (models + session + seed), LLM adapter
  (+ fake/anthropic/openai_compat providers + privacy registry + payload recorder),
  identity (`platform.identity`: local accounts behind an `IdentityProvider` port),
  auth/RBAC (`platform.auth`: JWT, `require_role`), audit log, feature registry
  (`FeatureModule`, flags loader), graphs runtime (Postgres checkpointer), events.
- **features/** — the product features, each hexagonal:
  - `features/qa/` (F1 cited Q&A): `domain/` (fusion, citation verification,
    guardrails), `ports.py` (`PersonalDataSource`), `service.py` (pipeline steps +
    prompts), `graph.py` (the fixed answer graph), `adapters/` (docx/pdf parse,
    draft store, ingest, hybrid retrieve, embeddings, personal source, question
    repo, golden repo), `api.py`, `schemas.py`, `public.py`, `module.py`.
  - `features/alerts/` (F2 early warning): `domain/` (statistics, tiering,
    evidence), `ports.py` (`SignalSource`), `service.py` (`recompute_alerts`),
    `adapters/` (synthetic source, minutes parser/ingest), `graph.py` (alert +
    check-in graphs), `api.py`, `module.py`.
  - `features/_template/` — copy-me skeleton for new features.
- **api/** — composition: app factory (mounts enabled features under `/api/v1/<name>`,
  `/api/v1/meta`, guarded `/dev/*`), dependencies, auth/admin/me/dev routes.

## Request path (F1)

`POST /api/v1/qa/chat` → `run_answer_graph` (BUILD-SPEC §7 / SRS §3 fixed topology):
`guard_input → route → {personal | out_of_scope | policy → retrieve → gate → generate
→ verify → grounding_check → guard_output → respond}` + `llm_error`.

Defence layers, in order: input guardrails (length, PII redaction, injection,
other-person, **identity registry**) → scope classifier (fails open) → retrieval
gate (dense score + lexical overlap) → claims schema → grounding judge with exact
quote check → numbers/dates check → output guardrails.

## Privacy: names never reach a model (AGENTS.md rule 6)

- People are `pid`s (HMAC). Display names live only in `person_identity`.
- At startup (and after `/dev/seed`) the app loads every `pid → display_name` pair
  into the adapter's `IdentityRegistry` (`register_identities`). A pilot deployment
  refuses to start if that load fails; dev/demo log a warning.
- `guard_input` refuses a question that contains a registered name (`person_name`)
  before any model call. The adapter's `scan_messages` is the last line of defence
  for names arriving by another road (e.g. inside a chunk): the provider is not
  contacted and the API returns the typed 422 problem `llm_privacy_violation`.
- The fake provider records every outbound payload (`GET /dev/llm-payloads`); the
  e2e asserts that no display name appears in any of them.
- Open: how names of people added later are registered without a restart, and
  short/common display names (QUESTIONS.md Q18).

## API surface

- Base `/api/v1`; `/health` stays at the root for orchestration healthchecks.
- All `/api/v1` routers except `auth` and `meta` require a bearer token
  (router-level `Depends(get_auth_user)`); role checks are real FastAPI
  dependencies (`require_role`). The asker of a chat question is always the
  token's pid.
- `GET /api/v1/meta` → `{version, env, enabled_features}` (frontend feature gating).
- Alerts carry `display_name` for the roles allowed alert details (manager own
  team, HR); the CEO gets every alert unnamed while QUESTIONS Q7 is open.
- Errors are RFC-9457 problem details `{type, title, status, detail, code}`.
- The committed `openapi.json` (regenerate: `uv run --project backend python scripts/gen_openapi.py`)
  is the contract snapshot; the frontend types are generated from it
  (`npm run gen:api`); CI fails on drift of either.
- `/dev/*` exist only in dev/test/demo (`/seed`, `/reset`, `/clock/advance`,
  `/audit`, `/llm-payloads`, …). `/dev/reset` rebuilds the whole demo dataset.

## Frontend

- `app/App.tsx` — shell: login gate, role-gated routes (`/` chat, `/alerts` for
  manager|hr|ceo, `/my-data` for everyone, `/console` for manager|hr|ceo in
  dev/test/demo), first-login transparency notice. Client gating is navigation
  only — the server enforces every rule.
- `features/` — `chat` (citations), `alerts` (list + evidence + feedback/approve),
  `notice` (notice modal, my data categories), `auth` (login).
- `console/` — admin / test console (dev-only, English labels allowed).
- `shared/` — typed API client, `i18n/fa.ts` (the only place Persian UI strings
  live), `rtl/jalali.ts` (Jalali dates, ADR-0006).
- Auth: access token in memory, refresh token in an httpOnly cookie.

## Tests and stacks

| Layer | Where | Stack |
|---|---|---|
| unit | `backend/tests/unit` | pure, no DB |
| integration | `backend/tests/integration` | own database `hr_test` on the dev Postgres (recreated per run), fake LLM, mock embeddings, `config-test` |
| contract | `backend/tests/contract` | LLM adapter against fakes |
| data | `data/tests` | generator determinism |
| e2e | `e2e/` (Playwright) | disposable stack `infra/docker-compose.test.yml` (ADR-0005) |
| eval | `eval/` | dev stack with real e5 embeddings |

The disposable stack is deterministic: `LLM_PROVIDER=fake` with a JSON script
(`e2e/llm-script.json` → `LLM_FAKE_SCRIPT`; canned replies per question, `"$echo"`
restates the best-matching chunk), `EMBED_PROVIDER=mock`, tmpfs Postgres migrated
inside the api container. `make demo` and the e2e's `beforeAll` share one data
path: `POST /dev/reset`.

The synthetic timeline is frozen (`data/synthetic/generated/meta.json`:
`anchor_monday`, `reference_now`); `recompute_alerts` evaluates it as of
`reference_now`, never as of the wall clock, so "new hire" tiers do not drift.
An injected `Clock` still wins.

## Feature flags

`config/flags.yaml` (all numeric/boolean tunables DEMO_DEFAULT), env override
`HR_FLAG_<NAME>=1|0`. Disabled features are not mounted; meta reflects reality.

## Adding a feature (checklist)

1. Copy `features/_template` + `frontend/src/features/_template`; rename.
2. Add domain/ports/service/adapters/api/schemas; register in `features/registry.py`;
   add the flag in `config/flags.yaml` (default OFF).
3. Alembic revision(s) for its own tables only (forward-only; expand/contract).
4. Permissions + RBAC rows + audit actions (M5 machinery).
5. Tests: unit (pure), integration (DB + fake LLM), contract (ports); e2e if user-visible.
6. Synthetic fixtures (`synthetic: true` marker); eval updates if answers change.
7. Update BUILD-SPEC (FR/AT ids) + CHANGELOG; PR; CI green; GATE.

## Data model notes

- `document` rows are per version (composite PK `doc_id + version`, FR-03); `chunk`
  references `(doc_id, version)` and carries the pgvector embedding + generated
  `text_tsv` for the lexical leg. Retrieval refuses mixed `embed_model` values.
- Person references are only `pid` (HMAC — `core.ids`); display names live solely in
  `person_identity`.
- `app_user.pid` has an FK to `person`, so `TRUNCATE person CASCADE` removes the
  demo accounts — which is why `/dev/reset` re-seeds the full dataset.
- Question/answer/escalation PKs are the shared `q_id` (one answer/escalation per
  question, BUILD-SPEC §3); `question.trace` holds the per-node trace.
- Document/chunk ids are content-addressed (`doc-leave:v2:ماده-3`) — they identify
  policy content, not software entities; entities (question, alert, …) use UUID-based
  ids. See ADR-0004.

## Graphs (M6)

LangGraph graphs live inside each feature's `graph.py` with the shared Postgres
checkpointer (`platform.graph_runtime`): the F1 answer graph above, and in
`features/alerts` the alert graph (compute → human review `interrupt` → apply HR
decisions) and the check-in graph (ask → `interrupt` → persist). Modules expose
them as lazy `graphs()` factories.
