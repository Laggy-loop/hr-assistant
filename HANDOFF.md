# HANDOFF — 2026-11-20

Persian HR Assistant (`D:\indust`) — resume packet. Written so a fresh agent session can
continue without asking the human anything except the one open gate.

- **task** — Resume the build at **M4 (F2 early-warning signal pipeline)** from the committed
  GATE 1 state, per `docs/BUILD-SPEC.md`, keeping F1 (M1–M3) untouched.

- **status** — `in_progress`
  - M0–M3 complete; 52 tests green twice consecutively (2026-11-19).
  - GATE 1 deliverables implemented and demoed: `eval/demo_f1.py` passed all 4 beats with the
    real LLM (cited Persian answer with v1→v2 version switching, «نمی‌دانم» + escalation,
    personal-data labelled balance / informal refusal).
  - **GATE 1 formal human approval is NOT recorded** — confirm with the human before writing M4 code.
  - M4 not started: `backend/signals/` contains only `__init__.py`.

- **output** (verified deliverables; branch `m0-scaffold`, clean worktree @ `4a950e5`)
  - F1 ingest + retrieval: `backend/rag/` — docx parse, ingest with FR-03 supersede logic,
    hybrid retrieval (dense pgvector HNSW + lexical tsvector + RRF). AT-F1-01 hit-rate 1.0 (v1 and v2).
  - LLM: `backend/agents/llm.py` (adapter, privacy guard, structured parsing) + `providers/`
    (`mock`, `anthropic`, `openai_compat`); pseudonymization `backend/agents/pseudonym.py` (AT-LLM-01).
  - F1 answers: answer pipeline with citation verification + unknown/escalation (FR-04),
    version-switch citations (FR-03), `PersonalDataSource` stub (FR-05),
    `backend/api/routes/{health,chat}.py`, `backend/i18n/fa.py`.
  - DB: full schema + alembic `backend/alembic/versions/` (0001–0004); M4 tables
    (`signal_event`, `baseline`, `alert`, `feedback`, `checkin`) already exist.
    Demo seed: `backend/db/seed_demo.py`.
  - Synthetic data: `data/synthetic/generate.py` → `data/synthetic/generated/`
    (8 fictional people incl. P-INTRO/P-TALK/P-NEW/P-MGR/P-CTRL, 12-week timelines,
    3 policy docx × v1/v2 differing in one clause, minutes Format A, golden set 15 items). Deterministic.
  - Eval/demo: `eval/eval_f1_retrieval.py` (`make eval`), `eval/demo_f1.py` (`make demo`),
    `eval/golden_f1.jsonl`.
  - Config: `config/{retrieval,signals,app}.yaml` (DEMO_DEFAULT only), ADRs `docs/decisions/ADR-0001…0002`.

- **sources** (read these before acting; facts above came from git history + repo + project memory)
  - `AGENTS.md` — hard rules: no real data ever; LLM only via the adapter + pseudonymization;
    never invent thresholds; no verdict language in alerts; F1 citations must exist in retrieved chunks.
  - `docs/BUILD-SPEC.md` — the spec; §14 = milestones (**M4 row is the brief**; AT-F2-01…08 = acceptance);
    §15 = forbidden actions.
  - `docs/QUESTIONS.md` — open decisions; agents may append, never resolve. M4-relevant now:
    **Q2** (unified F2 signal list — PRD's 4 vs scenario's 4), **Q4** (cold-start baseline),
    Q3 (`repeat_question` flag stays OFF), T6 (LangGraph vs plain code).
  - `docs/PRD-hr-assistant-fa.md` — Persian product intent; conflicts → QUESTIONS.md, never self-resolved.
  - `config/signals.yaml` — signal/window/baseline/combination/alert skeleton (DEMO_DEFAULT, not a decision).
  - `.env.example` — env shape; real values live in git-ignored `.env`
    (HY24 openai_compat). **Never print or copy `.env` contents.**
  - Git history on `m0-scaffold`: `8df2d27` (M1) → `8f04539` (M2) → `e242867` + 2 fixes (M3)
    → `4a950e5` (GATE 1).
  - Makefile → `scripts/*.sh`: `make setup | dev | test | eval | demo | down`.

- **next owner** — a fresh ZCode session in `D:\indust` (this file + the memory index carry the context).
  1. Ask the human: "Is GATE 1 approved?" — do not start M4 until yes.
  2. Live-verify first: `make dev`, check `docker compose -f infra/docker-compose.yml ps` is healthy,
     then `make test` (52 expected) and `make eval` — before touching anything.
  3. Then M4 per BUILD-SPEC: SignalSource + SyntheticSource (ClickUp stub), MinutesParser
     (python-docx), weekly features, robust baselines (median/MAD + EWMA), CUSUM, weighted
     combination (≥2 sustained signals), tiers A/B/C (C needs HR approval), LLM evidence-only
     explanations; AT-F2-01…08 green.

- **do-not-assume** (re-verify live before any consequential claim)
  1. **GATE 1 approval** — demo passed, but no recorded human sign-off. Ask first.
  2. **The stack is DOWN as of this handoff (2026-11-20)** — `docker compose -f infra/docker-compose.yml ps`
     returned nothing running. `make dev` and watch it come up; don't trust "it worked yesterday".
  3. **LLM reachability** — provider chosen via `LLM_PROVIDER` env; HY24 base
     `https://houshyar24.ir/api/openai/v1`, model slug `code/gpt-6-luna`, key in `.env` only.
     Endpoint may be down or key stale — test with one live call, never assume. ⚠️ The key was
     pasted into chat on 2026-11-19 — recommend rotation when convenient.
  4. **`backend/signals/` is empty** — no prior F2 code exists; M4 is greenfield.
  5. **Q2 is unresolved** — which 4 F2 signals win (PRD vs scenario) is the product owner's call;
     `config/signals.yaml` entries are DEMO_DEFAULT placeholders, not a decision.
  6. **Thresholds/windows are DEMO_DEFAULT**, metrics are TBD-PILOT — never present as validated.
  7. **Eval numbers** (hit-rate 1.0, unanswerable max_rrf ≈ 0.032) are on synthetic data only.
  8. **Branch naming deviates** — all of M1–GATE 1 lives on `m0-scaffold`
     (the one-milestone-per-branch rule was not kept). Trust `git log`, not branch names.
  9. **Machine quirks** — see memory `windows-docker-environment` (Docker Hub 403 → mirror
     pre-pull, 2GB WSL RAM cap, `MSYS_NO_PATHCONV` for docker args in Git Bash); embedding model
     cache at `D:\indust\.cache` (C: drive nearly full).
