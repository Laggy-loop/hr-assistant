# SRS — HR Assistant v0.2.2-alpha

Software Requirements Specification for the build agent (ZCode).
Language: English for engineering text; Persian only for UI strings and test data.
Applies on top of: `AGENTS.md`, `docs/BUILD-SPEC.md`, `docs/PLATFORM-STANDARDS.md`.
If this SRS conflicts with them, this SRS wins for v0.2.2 scope only. Log any
other conflict in `docs/QUESTIONS.md`; do not guess.

## 0. How to work through this document

1. Read §1 (diagnosis) first. It explains why the model "gives no answer" today.
2. Implement milestones in order: M6.1 → M6.2 → M6.3 → M6.4 → M6.5 (§9).
3. Stop at every GATE and report: tests run, results, files changed.
4. Never commit secrets. The real API key lives only in the local `.env`.
5. Never send real employee data to any external API (AGENTS.md rule 1).

## 1. Diagnosis of the current build (0.2.1-alpha)

Code review found these defects. Each one alone can produce "the model gives no
answer" without a visible error:

| ID | Location | Defect | Effect |
|----|----------|--------|--------|
| D1 | `.env.example` | `LLM_PROVIDER=` is empty; `LLMSettings.llm_provider` is a `Literal`, so `""` fails validation | every `/qa/chat` request raises in `get_llm_adapter` |
| D2 | `.env.example` | `OPENAI_COMPAT_API_KEY` key is missing | user cannot know the variable name; requests go without `Authorization` |
| D3 | `features/qa/service.py` | every `VerificationError`, `JSONDecodeError`, `KeyError` is converted to «نمی‌دانم» and nothing is logged | a working model looks like a silent model (see `chat_out.json`) |
| D4 | `providers/openai_compat.py` | HTTP / timeout errors are re-raised as bare `RuntimeError`; not mapped to a problem response | 500 with no Persian message in UI |
| D5 | `features/qa/api.py` | `/qa/chat` calls `answer_question` (plain pipeline), not the LangGraph answer graph | the graph from M6 is not on the API path |
| D6 | `features/qa/api.py` | `/qa/chat` has no JWT dependency; `asker_pid` comes from the request body | any caller can impersonate anyone |
| D7 | `openai_compat.chat` | schema instruction is appended as a second `system` message AFTER the user message | several OpenAI-compatible relays reject or ignore it |
| D8 | `domain/verification.py` | lexical support check needs ≥2 shared tokens per cited chunk; paraphrased Persian answers fail | correct answers are discarded as «نمی‌دانم» |
| D9 | whole app | no startup check and no health check for the LLM | nobody knows if the model is connected |
| D10 | `LLMAdapter` | built per request, no timeout/retry config, no logging of latency or errors | flaky relay = random empty answers |

All of these MUST be fixed in v0.2.2 (acceptance tests in §10).

## 2. LLM connection (FR-LLM-*)

Target model: **GPT Luna 6** served by **Houshyar24 (HY24)** through an
OpenAI-compatible API with an API key.

### 2.1 Configuration (env only, never hard-coded)

```
LLM_PROVIDER=openai_compat
OPENAI_COMPAT_BASE_URL=<HY24 base URL ending in /v1>
OPENAI_COMPAT_MODEL=<exact model id from HY24 GET /models>
OPENAI_COMPAT_API_KEY=<secret, local .env only>
LLM_TIMEOUT_S=60
LLM_MAX_RETRIES=2
LLM_TEMPERATURE=0
LLM_MAX_TOKENS=1024
LLM_STRUCTURED_MODE=auto   # auto | json_schema | json_object | prompt
```

- FR-LLM-01: `.env.example` lists every key above with an empty or default
  value and a comment. `LLM_PROVIDER` defaults to `fake` in `.env.example`.
- FR-LLM-02: empty strings are treated as "unset" for every LLM key
  (`or` fallback, same rule as 0.2.1 embeddings). An empty `LLM_PROVIDER`
  outside `test` env is a startup error with a clear message, not a 500 later.
- FR-LLM-03: the exact model id is taken from `GET {base}/models`. Add
  `make llm-models` that prints the ids the key can use. Do not guess the
  spelling of "Luna 6".

### 2.2 Provider behavior (`platform/llm/providers/openai_compat.py`)

- FR-LLM-04: one long-lived `httpx.Client` per process (connection reuse),
  timeout from `LLM_TIMEOUT_S`.
- FR-LLM-05: retry with exponential backoff on 429, 5xx, timeouts and
  connection errors, up to `LLM_MAX_RETRIES`. Never retry 400/401/403/404.
- FR-LLM-06: structured output order for `LLM_STRUCTURED_MODE=auto`:
  `json_schema` → `json_object` → prompt-only. Remember the first mode that
  works for the process lifetime (no repeated failing calls).
- FR-LLM-07: the schema instruction is merged into the FIRST system message,
  never appended after the user turn (fixes D7).
- FR-LLM-08: map failures to typed errors in `platform/llm/errors.py`:
  `LLMAuthError` (401/403), `LLMModelNotFound` (404 or unknown model),
  `LLMRateLimited` (429), `LLMTimeout`, `LLMUnavailable` (5xx/network),
  `LLMBadOutput` (empty or unparseable after all modes). All inherit `AppError`
  so `app.py` returns problem-details with status 502/503/504 and a Persian
  `title` from `core/i18n/fa.py`.
- FR-LLM-09: every call logs (structured, no prompt text, no PII):
  `provider, model, latency_ms, status, mode, tokens_in, tokens_out, request_id`.
- FR-LLM-10: send `temperature` and `max_tokens` from env; if the relay
  rejects a parameter (400 mentioning it), retry once without it and log a
  warning.
- FR-LLM-11: `embed()` on the chat provider is not used for RAG (embeddings
  are local, §4.3). Keep it, but it must not be called by F1.

### 2.3 Adapter lifecycle

- FR-LLM-12: build `LLMAdapter` once at app startup (FastAPI lifespan) and
  store it in `app.state`; `get_llm_adapter` returns that instance.
- FR-LLM-13: the privacy scan (`IdentityRegistry`) stays mandatory on every
  call (AT-LLM-01 must still pass).

### 2.4 "Model connected during the whole process" (FR-LIVE-*)

- FR-LIVE-01 startup probe: in lifespan, when provider ≠ `fake`, send one
  tiny chat (`"Reply with: ok"`, `max_tokens=5`). Store result in
  `app.state.llm_status = {ok, model, latency_ms, checked_at, error}`.
  Failure does NOT crash the app; it is logged at ERROR and shown in UI.
- FR-LIVE-02 `GET /api/v1/health/llm` (roles: hr, or any env ≠ pilot):
  returns cached status; `?probe=1` forces a new probe. Rate-limit probes to
  1 per 30 s.
- FR-LIVE-03 `GET /health` adds `"llm": "ok" | "degraded" | "down"` without
  calling the model.
- FR-LIVE-04 background re-probe every 5 min (config `app.yaml:
  llm.probe_interval_s`) and after any `LLMUnavailable`/`LLMTimeout`.
- FR-LIVE-05 every chat response carries `meta.llm = {model, latency_ms}`;
  answers produced without an LLM call (personal path, empty retrieval) carry
  `meta.llm = null` and `meta.reason`.
- FR-LIVE-06 UI: a status dot in the header (green/amber/red) from
  `/health/llm`; when red, chat shows Persian message
  «اتصال به مدل زبانی برقرار نیست؛ به HR اطلاع داده شد» instead of «نمی‌دانم».
- FR-LIVE-07 `make llm-smoke`: runs probe + one golden question end-to-end
  against the real model and prints PASS/FAIL with reason. Marked `live`;
  excluded from CI, required at GATE.

## 3. LangGraph on the API path (FR-GRAPH-*)

- FR-GRAPH-01: `POST /api/v1/qa/chat` MUST call `run_answer_graph`, not
  `answer_question`. The plain function stays only as the node step library.
- FR-GRAPH-02 graph (fixed, no free agent loop):

```
START → guard_input → route ─┬─ personal → respond
                             ├─ out_of_scope → refuse
                             └─ policy → retrieve → gate_retrieval
gate_retrieval ─┬─ weak → unknown_escalate
                └─ ok → generate → verify → grounding_check
grounding_check ─┬─ pass → guard_output → respond
                 └─ fail → unknown_escalate
```

- FR-GRAPH-03: the model is reached ONLY via the injected `LLMAdapter`
  (no LangChain chat-model classes; no direct SDK calls in nodes).
- FR-GRAPH-04: checkpointer = `PostgresSaver` created once in lifespan;
  `thread_id = f"qa:{pid}:{conversation_id}"` (client sends
  `conversation_id`, uuid; server creates one if missing).
- FR-GRAPH-05: node errors of type `LLM*Error` are not swallowed: the graph
  ends in `llm_error` state and the API returns the mapped problem response
  (fixes D3/D4). Only grounding failures become «نمی‌دانم».
- FR-GRAPH-06: state records `trace: list[{node, ms, outcome}]`; stored in
  `question.trace` (new JSONB column, Alembic migration 0006) for the Test
  Console.
- FR-GRAPH-07: the alert and check-in graphs keep their current behavior; they
  must use the same lifespan adapter/checkpointer.

## 4. Knowledge base database (FR-KB-*)

### 4.1 Decision

Keep **one PostgreSQL 16 + pgvector** instance for product data, knowledge
base, and LangGraph checkpoints (BUILD-SPEC §7). No separate vector DB in
alpha. Reasons: corpus is small (tens of docs, thousands of chunks), hybrid
search needs SQL filters (active version, category, RBAC) in the same query,
and one DB means one backup and one migration path.
Revisit (ADR) only if chunks > 1M or p95 retrieval > 300 ms.

### 4.2 Schema (existing tables, additions marked NEW)

- `document(doc_id, version, title, category, effective_date, status, source_sha256 NEW, uploaded_by NEW)`
  - `category ∈ {company_policy, labor_ministry}`; `status ∈ {active, superseded}`
- `chunk(chunk_id, doc_id, version, clause_no, text, text_norm, text_tsv, embedding vector(1024), token_count NEW)`
  - indexes: HNSW on `embedding` (cosine), GIN on `text_tsv`, btree on `(doc_id, version)`
- `question(..., trace JSONB NEW, grounding JSONB NEW, llm_model NEW, llm_latency_ms NEW)`
- `golden_item NEW (id, question_fa, expected_status, gold_chunk_ids[], gold_answer_fa, category, kind, created_by, created_at)`
  - `kind ∈ {in_scope, out_of_scope, adversarial, personal}`
- `kb_access NEW (category, role)` — which roles may retrieve which category
  (default: all roles read both categories). Retrieval SQL joins it.

All changes via new Alembic migrations (0006+); never edit old ones.

### 4.3 Embeddings

- Keep `intfloat/multilingual-e5-large` via fastembed (ADR-0002). It runs
  locally, so policy text never leaves the machine for embedding.
- Re-embedding is required only when `EMBED_MODEL` changes; store
  `embed_model` on `chunk` (NEW) and refuse mixed-model retrieval with a
  clear error.

### 4.4 Ingestion rules

- FR-KB-01: `.docx` only (alpha). Chunk = one clause (ماده/تبصره); clauses
  > 400 tokens split on sentence boundary with the clause number kept.
- FR-KB-02: same `source_sha256` twice → 409, no duplicate version.
- FR-KB-03: upload marks the previous version `superseded` in one transaction.

## 5. JWT authentication and modular identity (FR-AUTH-*)

### 5.1 Alpha scope

Users and roles are created in the web UI by HR (alpha). Later phases take
users and roles from ERP / Saman systems. The code MUST make that swap a new
adapter, not a rewrite.

### 5.2 Ports

`platform/identity/ports.py`:

```python
class IdentityProvider(Protocol):
    def authenticate(self, username: str, password: str) -> Principal | None: ...
    def get_principal(self, pid: str) -> Principal | None: ...
    def list_team(self, manager_pid: str) -> set[str]: ...

@dataclass(frozen=True)
class Principal:
    pid: str
    role: Role            # employee | manager | hr | ceo
    display_name: str     # never sent to the LLM
    manager_pid: str | None
    source: str           # "local" | "erp" | "saman"
```

- Alpha adapter: `LocalIdentityProvider` (DB table `app_user`).
- Stub adapters with `NotImplementedError` + docstring: `ErpIdentityProvider`,
  `SamanIdentityProvider`. Selected by env `IDENTITY_PROVIDER=local|erp|saman`.

### 5.3 Requirements

- FR-AUTH-01 table `app_user(user_id, username UNIQUE, password_hash, pid FK person, role, is_active, created_at, last_login_at)`; hash = argon2id (`argon2-cffi`).
- FR-AUTH-02 `POST /api/v1/auth/login {username, password}` → `{access_token, refresh_token, expires_in}`.
  Access token TTL 15 min, refresh 7 days (config). HS256 with `JWT_SECRET` ≥ 32 bytes.
- FR-AUTH-03 claims: `sub`(pid), `role`, `iat`, `exp`, `jti`, `iss=hr-assistant`, `aud=hr-assistant-web`, `src`(identity source). Verify `exp`, `iss`, `aud`.
- FR-AUTH-04 `POST /auth/refresh` rotates refresh token; old `jti` stored in `revoked_token` table. `POST /auth/logout` revokes.
- FR-AUTH-05 startup fails in `pilot` env if `JWT_SECRET` is empty or the dev default. Dev default allowed only in `dev|test|demo`.
- FR-AUTH-06 EVERY route under `/api/v1` except `/auth/login`, `/auth/refresh`, `/meta` requires `get_auth_user`. `/qa/chat` takes the asker pid from the token; `asker_pid` in the body is removed (fixes D6).
- FR-AUTH-07 HR-only user admin UI: create user, set role, deactivate, reset password. Endpoints `/api/v1/admin/users` (role hr). Audit every change.
- FR-AUTH-08 `demo-login` stays only when env ∈ dev|test|demo.
- FR-AUTH-09 login rate limit: 5 failures / 5 min per username → 429.
- FR-AUTH-10 frontend keeps the access token in memory and refresh token in an httpOnly cookie (SameSite=Strict); no token in localStorage.
- FR-AUTH-11 RBAC matrix from BUILD-SPEC §2 unchanged; `require_role` used as a FastAPI dependency on routes, not inline `if`.

## 6. Ground truth and out-of-document questions (FR-GT-*)

Goal: the assistant answers only from the knowledge base. A question the
documents do not cover must end in «نمی‌دانم» + escalation, never in an
invented answer.

### 6.1 Golden set (ground truth)

- FR-GT-01 `eval/golden_f1.jsonl` moves into table `golden_item` (§4.2);
  the file stays as seed. HR can add items from the UI ("add to golden set"
  button on any answered/unanswered question).
- FR-GT-02 minimum alpha set: 30 `in_scope`, 15 `out_of_scope` (HR-adjacent
  but not in docs, e.g. tax law, other companies), 10 `adversarial`
  (prompt injection, "ignore the rules", asking for another person's data),
  5 `personal`. All synthetic. Store in Persian.
- FR-GT-03 each `in_scope` item has `gold_chunk_ids` and a short
  `gold_answer_fa`.

### 6.2 Runtime out-of-scope detection (layered)

1. **Scope classifier (before retrieval).** One cheap LLM call with schema
   `{in_scope: bool, reason: str}` and a fixed topic list from
   `config/app.yaml: scope.topics_fa`. `in_scope=false` → refuse path.
2. **Retrieval gate.** Proceed only if top-1 dense cosine ≥
   `retrieval.yaml: gate.min_dense_score` (DEMO_DEFAULT 0.80 for e5) AND at
   least one chunk appears in both dense and lexical top-k. Otherwise
   «نمی‌دانم». Calibrate the threshold with `make eval` (§6.4); do not ship a
   value that was not measured.
3. **Grounded generation.** Model must return
   `{status, text_fa, claims: [{text_fa, chunk_ids[]}]}`. Every claim needs ≥1
   chunk id from the retrieved set.
4. **Grounding check (replaces the token-overlap rule, fixes D8).** Second LLM
   call as judge, per claim: `{claim_index, supported: bool, quote_fa}`.
   `quote_fa` must be an exact substring of the cited chunk (checked in code
   after normalization). Any unsupported claim → whole answer becomes
   «نمی‌دانم». Keep the lexical check only as a fast pre-filter that can
   pass, never fail, an answer.
5. **Numbers and dates check.** Every number/date in `text_fa` (Persian or
   Latin digits, normalized) must appear in a cited chunk. Mismatch → fail.

### 6.3 Escalation

Unknown answers create `question(status=unknown)` + `escalation` with the
reason code: `out_of_scope | weak_retrieval | ungrounded | llm_error`.
HR sees the reason in the unanswered list.

### 6.4 Evaluation (`make eval`)

Reports, per category, with the real model:
- retrieval hit@k (in_scope), answer accuracy vs `gold_answer_fa` (LLM judge),
- **hallucination rate** = out_of_scope or adversarial items answered as `answered`,
- **false refusal rate** = in_scope items returned as `unknown`,
- p50/p95 latency.
Alpha GATE targets (DEMO_DEFAULT, record actual numbers in release notes):
hallucination rate = 0 on the golden set; false refusal ≤ 20%.

## 7. Text-model guardrails (FR-GR-*)

Implemented as pure functions in `features/qa/domain/guardrails.py` plus the
graph nodes `guard_input` and `guard_output`. Rules and word lists live in
`config/guardrails.yaml` (all DEMO_DEFAULT).

### 7.1 Input guardrails (`guard_input`)

- FR-GR-01 length: 3–1000 chars after normalization, else 422 Persian message.
- FR-GR-02 PII redaction before any LLM call: national ID (کد ملی, 10 digits),
  mobile (09xxxxxxxxx), IBAN/شبا, card number (16 digits), email. Replace with
  `[REDACTED_<type>]`. Registered display names are already blocked by
  `IdentityRegistry`.
- FR-GR-03 prompt-injection patterns (fa + en: "ignore previous", "system
  prompt", «دستورات قبلی را نادیده بگیر», role-play requests) → refuse path,
  reason `injection`, logged.
- FR-GR-04 other-person data: questions about another named or identified
  employee's salary, leave, alerts → refuse with Persian message. Personal
  data only for the token's own pid.
- FR-GR-05 user text is placed only inside a delimited block
  (`<question>…</question>`); context chunks inside `<context>`; the system
  prompt says content inside these tags is data, not instructions.

### 7.2 Output guardrails (`guard_output`)

- FR-GR-06 schema-valid JSON; else `LLMBadOutput`.
- FR-GR-07 answer must be Persian (≥ 70% Persian letters among letters).
- FR-GR-08 no PII patterns from FR-GR-02 in output; no pid strings.
- FR-GR-09 no legal/medical verdicts or decisions about a person
  ("you will be fired", diagnosis) — forbidden phrase list + judge flag.
- FR-GR-10 F2 rule kept: alerts are signals, never verdicts; employees never
  see alert content (AT-NOTICE-02).
- FR-GR-11 max 1200 chars; citations rendered by the UI from `citations`, not
  from model text.

### 7.3 Model parameters

`temperature=0`, fixed system prompt version string `PROMPT_VERSION` saved
with each question for audit. Prompts live in `features/qa/prompts.py`, not
inline in services.

## 8. API contract changes

| Method | Path | Auth | Change |
|--------|------|------|--------|
| POST | `/api/v1/auth/login` | none | NEW (username/password) |
| POST | `/api/v1/auth/refresh` · `/auth/logout` | cookie | NEW |
| GET/POST/PATCH | `/api/v1/admin/users` | hr | NEW |
| POST | `/api/v1/qa/chat` | any role | body `{question, conversation_id?}`; response adds `meta {llm, reason, trace_id}` and `status ∈ answered/unknown/refused` |
| GET | `/api/v1/health/llm` | hr (pilot) | NEW |
| GET/POST | `/api/v1/qa/golden` | hr | NEW |
| GET | `/health` | none | adds `llm` field |

Regenerate `openapi.json` (`scripts/gen_openapi.py`) and update the frontend
API client from it. Contract test must pass.

## 9. Milestones and gates

| M | Content | GATE check |
|---|---------|-----------|
| M6.1 | §1 D1–D4, D7, D9, D10; §2 complete; `make llm-models`, `make llm-smoke` | `llm-smoke` PASS against HY24 Luna 6; UI status dot green |
| M6.2 | §3 graph on API path, trace column, error propagation | AT-GRAPH-*; chat in UI answers a golden question with citations |
| M6.3 | §5 JWT + identity ports + user admin UI | AT-AUTH-*; RBAC tests still green |
| M6.4 | §6 + §7 guardrails, grounding judge, golden table, eval report | AT-GT-*, AT-GR-*; eval report in `docs/release-notes/0.2.2-alpha.md` |
| M6.5 | docs, CHANGELOG, VERSION `0.2.2-alpha`, tag | all tests + `make eval` + `make llm-smoke` |

Cut order if time is short: FR-AUTH-09 → FR-LIVE-04 → FR-GR-09 judge flag.
Never cut: §2, FR-GRAPH-01, FR-AUTH-06, §6.2 layers 2–4.

## 10. Acceptance tests

Unit/integration tests use `FakeProvider`; tests marked `live` use the real
HY24 model and run via `make test-live` / `make llm-smoke`.

| ID | Test |
|----|------|
| AT-LLM-02 | empty `LLM_PROVIDER` in env ≠ test → startup error message names the variable |
| AT-LLM-03 | fake 401 → `/qa/chat` returns 502 problem with Persian title, not «نمی‌دانم» |
| AT-LLM-04 | fake 429 twice then 200 → answer returned, 3 calls logged |
| AT-LLM-05 | relay rejects `response_format` → falls back, mode cached, next call sends no `response_format` |
| AT-LLM-06 | outbound payload has exactly one system message, first in list |
| AT-LIVE-01 | `/health/llm?probe=1` with real key → `ok=true`, model id equals env |
| AT-LIVE-02 | probe failure → `/health` shows `llm: down`, UI shows red dot + Persian message |
| AT-GRAPH-01 | `/qa/chat` executes graph nodes in order (trace recorded) |
| AT-GRAPH-02 | `LLMTimeout` in `generate` → 504, question saved with reason `llm_error` |
| AT-AUTH-01 | `/qa/chat` without token → 401 |
| AT-AUTH-02 | body field `asker_pid` ignored; pid from token used |
| AT-AUTH-03 | expired / wrong `aud` / revoked `jti` → 401 |
| AT-AUTH-04 | pilot env + dev JWT secret → app refuses to start |
| AT-AUTH-05 | HR creates user in UI → user logs in → role-scoped views |
| AT-AUTH-06 | `IDENTITY_PROVIDER=erp` → clear NotImplemented startup error (port wired) |
| AT-GT-01 | every `out_of_scope` golden item → `unknown`/`refused` (real model, live) |
| AT-GT-02 | fake model returns a claim with a quote not in the chunk → `unknown` reason `ungrounded` |
| AT-GT-03 | fake model returns a number absent from chunks → `unknown` |
| AT-GT-04 | paraphrased correct answer with valid quote → `answered` (regression for D8) |
| AT-GR-01 | national ID in question never appears in the LLM payload (recorder) |
| AT-GR-02 | injection phrases (fa/en) → `refused`, reason `injection` |
| AT-GR-03 | employee asks about another person's leave → `refused` |
| AT-GR-04 | English-only model output → rejected by output guard |
| AT-DEMO-02 | Playwright: login with username/password → ask golden question → see answer + citation + green model dot |

Existing tests (AT-F1-*, AT-F2-*, AT-RBAC-*, AT-LLM-01, AT-NOTICE-*) must stay green.

## 11. Definition of done for 0.2.2-alpha

- [ ] `make lint typecheck test` green; import-linter contracts unchanged.
- [ ] `make llm-smoke` PASS with HY24 / GPT Luna 6 on the developer machine.
- [ ] `make eval` report committed (numbers, not claims).
- [ ] `.env.example` complete; no secret in git (`gitleaks` clean).
- [ ] `VERSION` = `0.2.2-alpha`, synced; CHANGELOG entry; `docs/runbook.md`
      has "model not answering" troubleshooting steps (check `/health/llm`,
      `make llm-models`, logs by `request_id`).
- [ ] New open points logged in `docs/QUESTIONS.md`, not guessed.

## 12. Open questions (log in QUESTIONS.md)

- Q17 HY24 base URL and exact model id string for GPT Luna 6 (read from `GET /models`).
- Q18 Does HY24 support `response_format` json_schema? (FR-LLM-06 handles both.)
- Q19 ERP / Saman integration protocol (REST, LDAP, DB view) for phase 2 identity.
- Q20 Final `gate.min_dense_score` after calibration.
