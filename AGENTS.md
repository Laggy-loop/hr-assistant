# AGENTS.md — Persian HR Assistant (read this first)

Applies to every coding agent working in this repo (Claude Opus, ZCode/GLM, others). Keep this file short; details live in `docs/`.

## What we are building
A Persian-language HR assistant for organizations with "invisible" workforce (contract, field, flex staff). Two core features:
- **F1** — answers HR questions (leave, insurance, benefits) from versioned policy documents, always with a verified citation, or says "I don't know" and escalates.
- **F2** — early warning for attrition/burnout: compares each person against **their own baseline** and shows an explainable alert to the manager/HR.

**Prototype scope (approved): F1 + F2 + a minimal alerts view.** Nothing else unless `docs/BUILD-SPEC.md` says so.

## Sources of truth
- `docs/BUILD-SPEC.md` (English) — implementation spec, requirement IDs, milestones, acceptance tests. **Follow it.**
- `docs/PRD-hr-assistant-fa.md` (Persian) — product intent for humans. If it conflicts with BUILD-SPEC, stop and add the conflict to `docs/QUESTIONS.md`.
- `docs/QUESTIONS.md` — open decisions. **You must not resolve these yourself.**

## Hard rules
1. **No real data, ever.** No real employee, company, client or HR data in the repo, fixtures, prompts, notebooks, or logs. Synthetic only. (Prompts and code context may be sent to the vendor of your agent.)
2. **Never invent numbers.** Thresholds, weights and windows are config values labeled `DEMO_DEFAULT` in `config/*.yaml`, never presented as validated. Targets and metrics are `TBD-PILOT`.
3. **Open decisions (marked ⏳ in the PRD / listed in QUESTIONS.md):** build a stub or feature flag (default off), log it in QUESTIONS.md, move on. Do not guess.
4. **No automated consequential decisions** (firing, pay, contracts). Alerts never state a verdict ("will leave"); they list evidence vs. the person's own baseline.
5. **F1 answers must carry citations that exist in the retrieved chunks.** If no supporting source: answer "نمی‌دانم" (Persian) + record + escalate. Never fabricate a citation.
6. **LLM only through the adapter** (`backend/agents/llm.py`). Pseudonymize people before any LLM call (no real names, ever).
7. **Transparency model ("hybrid"):** employees see a notice (tool exists, which data categories it uses) and a "my data categories" page; alert details are visible only to manager/HR/CEO per the RBAC matrix. Employees never see alerts about themselves.
8. Do not add scope, features, or dependencies silently. Record deviations as a short ADR in `docs/decisions/NNN-title.md`.

## Stack (defaults; deviations need an ADR)
Python + FastAPI + Pydantic · LangGraph (3 graphs, no LangChain chains) · PostgreSQL + pgvector (single DB: relational, vectors, LangGraph checkpoints, audit log) · BGE-M3 embeddings · `hazm` for Persian normalization · `python-docx` for .docx · React + TypeScript + Vite + Tailwind (RTL) · Docker Compose · `uv` for Python deps · pytest, Playwright.
Do not hard-code library versions from memory: check current official docs, then pin in lockfiles.

## Persian / RTL rules
- Code, identifiers, comments, commit messages, and LLM instruction prompts: **English**.
- All user-facing text: **Persian**, only in `frontend/src/i18n/fa.ts` (and backend `backend/i18n/fa.py` for server messages). No Persian strings inline in components.
- Output language of the assistant: Persian. Normalize all Persian text (Arabic ي/ك → ی/ک, ZWNJ, digits) with one shared util; use it everywhere (ingest, query, tests).
- UI is RTL (`dir="rtl"`, use logical CSS properties start/end). Dates shown in Jalali; stored as ISO UTC.

## Workflow
- Work milestone by milestone (`docs/BUILD-SPEC.md` §14). **Stop at every `GATE`** and wait for human approval.
- Plan briefly first (files you will touch, tests you will add), then implement, then run tests. Say "done" only when the milestone's acceptance tests pass.
- Small commits, one milestone per branch. Never rewrite another agent's directory (see ownership below).
- Commands (created in M0): `make setup`, `make dev`, `make test`, `make eval`, `make demo`.

## Directory ownership (parallel work)
| Path | Owner agent (suggested, human may change) |
|---|---|
| `backend/rag/`, `backend/signals/`, `backend/agents/` | core-logic agent |
| `backend/api/`, `backend/db/`, `infra/` | scaffold agent |
| `frontend/` | frontend agent |
| `data/synthetic/`, `eval/` | data agent |
If you must touch another owner's path, make the smallest change and mention it in the PR description.
