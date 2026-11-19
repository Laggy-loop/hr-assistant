# BUILD-SPEC — Persian HR Assistant (prototype)

Status: v1.0 draft derived from `PRD-hr-assistant-fa.md` v1.3. Audience: coding agents. Language: English (UI strings are Persian, see AGENTS.md).
Legend: **MUST** = required. **TBD** = undecided, do not decide (stub + log in QUESTIONS.md). **DEMO_DEFAULT** = placeholder config value for the demo, not a claim.

## 0. How to use this spec
1. Read AGENTS.md, then this file. 2. Execute milestones in order (§14). 3. Stop at each GATE. 4. Every requirement has an ID (FR-xx) and acceptance tests (AT-xx); a requirement is done only when its tests pass. 5. If something is ambiguous or marked TBD: stub it, add an entry to `docs/QUESTIONS.md`, continue.

## 1. Scope
**In scope (prototype):** F1 cited Q&A over versioned policy documents; F2 early-warning alerts from per-person baselines; minimal alerts view; RBAC; hybrid-transparency notice; audit log; synthetic data; demo script.
**Out of scope:** profiles (F3), matching (F4), learning paths (F5), full dashboard (F6 beyond alerts view), psychological tests (F7; only a synthetic "trait prior" input), real integrations (ClickUp/ERP are interfaces + synthetic implementations), SSO, mobile, notifications.
**Non-goals:** replacing HR; automated decisions on firing/pay; real data.

## 2. Roles and access (RBAC)
Roles: `employee`, `manager` (own team only), `hr`, `ceo`.

| Capability | employee | manager | hr | ceo |
|---|---|---|---|---|
| Chat (F1) | ✔ | ✔ | ✔ | ✔ |
| See notice + "my data categories" | ✔ (self) | ✔ (self) | ✔ (self) | ✔ (self) |
| View alerts | ✘ (never about self) | ✔ own team | ✔ all | ✔ all |
| Give alert feedback | ✘ | ✔ | ✔ | TBD |
| Upload policy doc / minutes | ✘ | ✘ | ✔ | ✘ |
| View unanswered questions | ✘ | ✘ | ✔ | ✘ |
| View audit log | ✘ | ✘ | TBD | TBD |
| Trait/test data | self sees own result (stub) | ✘ | analysis only | TBD |
Demo auth: JWT with seeded demo users (one per role). Real SSO is TBD.
Every alert read and every document upload MUST write an audit row (FR-14).

## 3. Domain model (Postgres; SQLAlchemy 2 + Alembic)
All person references use a pseudonymous id `pid` (HMAC of internal id with a server secret). Real names live only in `person_identity` (never joined into anything sent to an LLM).

| Table | Key columns |
|---|---|
| `person` | pid, role, team_id, manager_pid, sensitivity (`low|normal|high`), status (`formal|informal`), start_date |
| `person_identity` | pid, display_name (synthetic in prototype) |
| `document` | doc_id, title, doc_type, version, effective_date, status (`active|superseded`) |
| `chunk` | chunk_id, doc_id, clause_no, text, embedding (pgvector), lexical fields |
| `question` | q_id, asker_pid, text, answer_status (`answered|unknown|escalated`), created_at |
| `answer` | q_id, text_fa, citations (jsonb), verified (bool) |
| `escalation` | q_id, summary, status, created_at |
| `signal_event` | id, pid, type, source, occurred_at, value (numeric/jsonb) |
| `baseline` | pid, signal_type, params (jsonb), confidence (`low|medium|high`), updated_at |
| `alert` | alert_id, pid, tier (`A|B|C`), evidence (jsonb), explanation_fa, status, created_at |
| `alert_feedback` | alert_id, by_pid, label (`useful|not_relevant`), created_at |
| `checkin` | id, manager_pid, pid, observation (enum + short note), week |
| `notice_ack` | pid, notice_version, acked_at |
| `audit_log` | id, actor_pid, action, object_type, object_id, at (append-only) |
LangGraph checkpoint tables live in the same database.

## 4. Requirements and acceptance tests

### F1 — cited answers
| ID | Requirement | Acceptance tests |
|---|---|---|
| FR-01 | Hybrid retrieval (dense + lexical, rank fusion) over **active** document versions | AT-F1-01 retrieval returns the gold clause in top results for every item in `eval/golden_f1.jsonl` (threshold: DEMO_DEFAULT) |
| FR-02 | Answer cites document title, clause, version, effective date; every cited `chunk_id` MUST exist in the retrieved set and support the claim | AT-F1-02 answer with a fabricated chunk_id is rejected by the verifier; AT-F1-03 each golden answer has ≥1 valid citation |
| FR-03 | Version handling: uploading a new version marks the old `superseded` (kept for audit); answers use the active version | AT-F1-04 same question before/after uploading v2 gives different, correctly cited answers |
| FR-04 | No supporting source → Persian "I don't know" + `question` row `unknown` + `escalation` with conversation summary | AT-F1-05 out-of-corpus question → status `unknown`, escalation exists, no citation |
| FR-05 | Personal answers (e.g. remaining leave) via `PersonalDataSource` interface; prototype uses a synthetic implementation | AT-F1-06 personal question returns value from synthetic source and labels it as such; informal person with no record → explains it cannot answer personally and names who to contact (config) |

### F2 — alerts
| ID | Requirement | Acceptance tests |
|---|---|---|
| FR-06 | `SignalSource` interface with implementations `SyntheticSource` and `ClickUpSource` (read-only stub). Signals enabled by default: `task_slip` (small tasks late/slipping), `meeting_participation` (from minutes), `checkin_observation`. `leave` optional. **Flags default OFF (undecided):** `repeat_question`, `office_presence` | AT-F2-01 flags OFF produce no events of those types |
| FR-07 | Per-person baseline per signal using robust statistics (rolling median/MAD or EWMA); optional trait prior shrinks toward history as data accumulates; confidence `low|medium|high` by amount of history | AT-F2-02 introvert fixture (always low participation) → no alert; talkative fixture with drop → alert; AT-F2-03 little history → confidence `low` and no alert (or alert marked low confidence per config) |
| FR-08 | Deviation = robust deviation of recent window vs own baseline; gradual drift via CUSUM. Combine with transparent weighted rules; alert only when deviation is **sustained** and in **more than one** signal (all values DEMO_DEFAULT in `config/signals.yaml`) | AT-F2-04 single-signal blip → no alert; sustained multi-signal drift → alert |
| FR-09 | Explanation (Persian) generated by the LLM **from structured evidence only**: which signals, which windows, vs which baseline. It MUST NOT state a verdict or prediction about leaving | AT-F2-05 explanation references only signals present in `evidence`; blocklist test: no phrases asserting the person will leave/quit |
| FR-10 | Tier from role/sensitivity: A = new non-critical hire (suggest knowledge capture), B = team member (suggest workload relief + conversation), C = manager (suggest HR routine, private + formal meetings; HR confirmation required before manager sees it) | AT-F2-06 fixtures map to expected tiers; tier C stays `pending_hr` until HR approves |
| FR-11 | Manager/HR give feedback `useful|not_relevant`; stored | AT-F2-07 feedback persisted and visible to HR |
| FR-12 | Minutes ingestion from `.docx` → per-person contribution counts per meeting; raw text discarded after extraction (store file hash + counts) | AT-F2-08 fixture docx → expected counts; deviation from format → LLM structured-extraction fallback validated by Pydantic, else reject with clear error |

### Cross-cutting
| ID | Requirement | Acceptance tests |
|---|---|---|
| FR-13 | RBAC per §2, enforced in the service layer (and Postgres RLS where practical) | AT-RBAC-01 employee gets 403 on alerts (including about self); AT-RBAC-02 manager sees own team only; AT-RBAC-03 CEO sees all |
| FR-14 | Append-only audit log for alert reads, document uploads, feedback, notice acks | AT-AUD-01 each action creates a row |
| FR-15 | Hybrid-transparency notice: shown at first login (versioned), ack stored; `GET /me/data-categories` lists categories used about the caller (not alerts) | AT-NOTICE-01 ack stored; AT-NOTICE-02 endpoint never returns alert content |
| FR-16 | LLM adapter + pseudonymization: LLM calls receive `pid`s only; adapter exposes `chat(messages, schema=None)` and `embed(texts)` with providers `anthropic` (default) and `openai_compat`; model ids from env | AT-LLM-01 test asserts no `display_name` ever appears in any outbound LLM payload (mock provider records payloads) |

## 5. F1 pipeline
1. **Ingest** (`backend/rag/ingest.py`): `.docx`/`.md` → text → shared Persian normalizer → **structure-aware chunking** by clause (`ماده N`, numbered sub-clauses) keeping `clause_no`; metadata: doc_id, version, effective_date → embed → store. (Real clause formatting is TBD; synthetic docs follow the format in §11.)
2. **Query:** normalize → dense + lexical retrieval → rank fusion → filter (active version, caller access) → optional reranker (cut first if time is short).
3. **Generate:** English system prompt: answer only from provided chunks, in Persian, cite chunk ids, say unknown if unsupported.
4. **Verify:** rule check that every cited id ∈ retrieved ids and cited clause text supports the claim (cheap lexical/semantic check; optional second LLM check). Fail → unknown + escalate.
5. **Respond:** `Answer` object (below).

```python
class Citation(BaseModel):
    chunk_id: str; doc_id: str; doc_title: str
    clause_no: str; version: str; effective_date: date

class Answer(BaseModel):
    status: Literal["answered", "unknown", "escalated"]
    text_fa: str
    citations: list[Citation] = []
    escalation_id: str | None = None
```

## 6. F2 pipeline
`SignalSource` → `signal_event` → weekly feature windows (window length: DEMO_DEFAULT) → per-person baseline → robust deviation per signal → CUSUM drift → rule-based combination (weights in config) → alert candidate → tier → LLM writes `explanation_fa` from evidence only → store `alert` → shown in alerts view → feedback.

```python
class EvidenceItem(BaseModel):
    signal: Literal["task_slip", "meeting_participation", "checkin_observation", "leave"]
    window: tuple[date, date]
    description_en: str          # machine-readable summary, e.g. "participation well below own baseline for sustained period"
    baseline_confidence: Literal["low", "medium", "high"]

class AlertOut(BaseModel):
    alert_id: str; pid: str; tier: Literal["A", "B", "C"]
    evidence: list[EvidenceItem]; explanation_fa: str
    suggested_response_fa: str; status: Literal["pending_hr", "visible", "closed"]
```
Never produce scores framed as probabilities of leaving. Show evidence, not verdicts.

## 7. LangGraph graphs (Python)
Use LangGraph with the PostgreSQL checkpointer and its human-in-the-loop interrupt mechanism (check current official docs for exact API; do not rely on memory). No LangChain chains/agents. Fixed graphs, no free tool selection.
1. **answer_graph:** normalize → retrieve → generate → verify → (answer | escalate).
2. **checkin_graph:** assistant asks manager short check-in → interrupt until manager responds (may be hours later) → persist `checkin` → end.
3. **alert_graph:** compute deviation → build alert → if tier C: interrupt for HR approval → publish to manager view.
Fallback allowed (ADR required): same logic as plain functions + a status column in Postgres.

## 8. API (FastAPI; OpenAPI auto-generated)
`POST /auth/demo-login` · `POST /chat` → Answer · `GET /me/notice` · `POST /me/notice/ack` · `GET /me/data-categories` · `GET /alerts` (RBAC filtered) · `GET /alerts/{id}` · `POST /alerts/{id}/feedback` · `POST /alerts/{id}/approve` (hr, tier C) · `POST /checkins` · `GET /questions/unanswered` (hr) · `POST /documents` (hr, upload new version) · `POST /minutes` (hr, .docx) · `POST /signals/recompute` (hr/dev) · `GET /audit` (TBD role).

## 9. Frontend views (React + TS, RTL, Persian)
1. **Login (demo):** pick a demo user per role. 2. **Notice modal** at first login. 3. **Chat** with citation chips (title · clause · version). 4. **My data categories** page. 5. **Alerts view** (manager/HR/CEO): list + detail with evidence, explanation, suggested response, feedback buttons; tier C shows "pending HR approval" for HR. 6. **HR tools:** upload policy version, upload minutes, unanswered questions list (cut first if time is short). 7. **Check-in form** (minimal; cut after #6 if needed; the API stays).
Font: an open-source Persian font (e.g. Vazirmatn; confirm license before bundling). Jalali calendar library: choose and record in an ADR.

## 10. Config (`config/*.yaml`)
All thresholds, window lengths, weights, retrieval parameters, flags. Every numeric value is `DEMO_DEFAULT` with a comment `# not validated; calibrate in pilot`. UI/docs must never present them as validated results.

## 11. Synthetic data (`data/synthetic`, seeded RNG, reproducible)
- **People (fictional names):** `P-INTRO` introvert, low steady participation (no alert expected); `P-TALK` talkative with gradual drop (alert tier B expected); `P-NEW` new non-critical hire with slipping tasks (tier A); `P-MGR` manager with gradual multi-signal drift (tier C, pending HR); `P-CTRL` stable control. Plus an informal-status person with no personal record.
- **Timelines:** weekly signal events for N weeks (N: DEMO_DEFAULT) shaped like ClickUp tasks (`id, name, status, due_date, date_closed, assignee_pid`).
- **Policy docs (fictional, Persian):** 3 documents (leave, insurance, benefits) in `.docx` with `ماده N` clauses; `v1` and `v2` differ in exactly one clause (for AT-F1-04). Do not copy real company policies.
- **Minutes `.docx` (Format A, assumption):** header lines (title, date, attendees) then paragraphs `Name: statement`. One file per meeting. Real format is TBD (Q17: format is .docx, anonymized sample pending); isolate parsing behind `MinutesParser` so a new format only needs a new parser.
- **Golden set `eval/golden_f1.jsonl`:** question, expected clause_no, expected doc, answerable (bool), include out-of-corpus questions.

## 12. Meeting-minutes parser (`backend/signals/minutes.py`)
`python-docx`: iterate paragraphs and tables; detect speaker turns by Format A; map names → `pid` via roster (alias list); count contributions per person per meeting; discard raw text; store file hash + counts. On unparseable structure: fallback to LLM structured extraction (JSON schema, Pydantic validation) using pseudonymized roster; if still invalid → reject with a clear error, do not guess.

## 13. Logging and observability
Structured JSON logs; never log message text of real users; in prototype, synthetic only. LLM call tracing via self-hosted tool is TBD; for now log metadata (model, latency, token counts) only.

## 14. Milestones (stop at every GATE)
| # | Deliverable | Done when |
|---|---|---|
| **M0** | Repo scaffold: backend (FastAPI health), frontend shell (RTL, Persian font, `fa.ts`), Docker Compose (api, frontend, postgres+pgvector), Makefile, config skeleton, `docs/QUESTIONS.md` | `make setup && make dev` runs; `make test` passes a smoke test. **GATE 0:** human reviews structure |
| **M1** | DB schema + migrations; Persian normalizer util (+ tests); synthetic generator (people, timelines, policy docx v1/v2, minutes docx, golden set); LLM adapter + mock provider; pseudonymization | AT-LLM-01 passes; generator is deterministic |
| **M2** | F1 ingestion + hybrid retrieval + `make eval` for retrieval | AT-F1-01 |
| **M3** | F1 generation + citation verification + unknown/escalation + version switch + personal-data stub | AT-F1-02…06. **GATE 1:** demo F1 |
| **M4** | F2: sources, minutes parser, baselines, deviation, combination, tiers, explanation | AT-F2-01…08 |
| **M5** | RBAC, audit log, notice, my-data page, alerts view, feedback, HR approval for tier C | AT-RBAC-*, AT-AUD-01, AT-NOTICE-* . **GATE 2:** demo F2 + alerts |
| **M6** | LangGraph graphs (or ADR for fallback); check-in flow | graph tests pass |
| **M7** | End-to-end demo script + Playwright test + README/runbook | AT-DEMO-01. **GATE 3:** final review |

**AT-DEMO-01 (Playwright):** (1) employee asks a policy question → cited answer; (2) out-of-corpus question → "I don't know" + appears in HR unanswered list; (3) HR uploads v2 → same question answered from v2; (4) recompute signals → manager sees alert for `P-TALK` with explainable evidence; (5) `P-INTRO` produces no alert; (6) roles respected per §2, audit rows written; (7) employee sees the notice and can open "my data categories" but not alerts.

**Suggested cut order if time is short:** reranker → unanswered-questions view → check-in form UI → LangGraph for `answer_graph` (use plain functions). The core loop question → signal → alert is never cut.

## 15. Things an agent must not do
- Do not decide TBD items. Do not invent thresholds as "facts". Do not add real data or real names. Do not log/send real names to an LLM. Do not add verdict language to alerts. Do not silently change scope or stack.
