"""F1 answer pipeline (BUILD-SPEC §5 steps 3-5, FR-02..FR-05).

retrieve → generate (LLM, structured output, Persian text, chunk-id citations)
→ verify (cited ids must exist in the retrieved set AND the cited clause must
support the claim — cheap lexical check) → Answer, or «نمی‌دانم» + question
row (unknown) + escalation with a summary (FR-04).

The LLM is only reached through the adapter (privacy-scanned); the system
prompt is English, the answer text Persian (AGENTS.md language rules).
Structured-output schema asks the model for `cited_chunk_ids`; citation
metadata (title/version/date) is filled by the verifier from retrieved rows —
the model can never fabricate citation metadata, only reference ids.

Graph orchestration (answer_graph) stays plain functions here; LangGraph
wrapping is milestone M6 (cut-first candidate per BUILD-SPEC §14).
"""

from __future__ import annotations

import json
import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agents.llm import ChatMessage, LLMAdapter
from backend.db.models import Answer as AnswerRow
from backend.db.models import Escalation, Person, Question
from backend.i18n.fa import MESSAGES_FA
from backend.rag.embeddings import EmbeddingProvider
from backend.rag.normalizer import normalize_fa
from backend.rag.personal import (
    is_personal_intent,
    load_app_config,
    personal_answer_for,
)
from backend.rag.retrieve import RetrievedChunk, retrieve

ANSWER_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["answered", "unknown"]},
        "text_fa": {"type": "string"},
        "cited_chunk_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["status", "text_fa", "cited_chunk_ids"],
}

SYSTEM_PROMPT_EN = (
    "You are an HR policy assistant. Answer ONLY from the numbered context "
    "chunks provided by the user. Answer in Persian (Farsi). For every claim "
    "you make, cite the chunk id(s) that support it in cited_chunk_ids. If no "
    "chunk supports an answer, set status to 'unknown' and write exactly: "
    "«نمی‌دانم». Never invent chunk ids, never use outside knowledge."
)

_FA_STOPWORDS = {
    "از", "به", "با", "در", "که", "را", "است", "برای", "هر", "و", "یا", "تا",
    "این", "آن", "های", "می", "شده", "شود", "باید", "قابل", "بر", "نیز", "اما",
}

# Support check thresholds — DEMO_DEFAULT heuristics (spec §5: "cheap lexical
# check"; an optional second LLM check is a cut-first candidate).
SUPPORT_MIN_TOKEN_OVERLAP = 2


class Citation(BaseModel):
    chunk_id: str
    doc_id: str
    doc_title: str
    clause_no: str
    version: str
    effective_date: date


class Answer(BaseModel):
    status: Literal["answered", "unknown", "escalated"]
    text_fa: str
    citations: list[Citation] = Field(default_factory=list)
    escalation_id: str | None = None


class VerificationError(RuntimeError):
    """A generated answer failed citation verification (e.g. fabricated chunk id)."""


def _significant_tokens(text: str) -> set[str]:
    return {t for t in normalize_fa(text).split() if len(t) >= 3 and t not in _FA_STOPWORDS}


def _citation_for(chunk: RetrievedChunk) -> Citation:
    return Citation(
        chunk_id=chunk.chunk_id, doc_id=chunk.doc_id, doc_title=chunk.doc_title,
        clause_no=chunk.clause_no, version=chunk.version,
        effective_date=chunk.effective_date,
    )


def build_context_block(chunks: list[RetrievedChunk]) -> str:
    lines = [f"[{c.chunk_id}] (doc: {c.doc_title}, ماده {c.clause_no}, version {c.version})\n{c.text}"
             for c in chunks]
    return "\n\n".join(lines)


def generate_from_llm(query: str, chunks: list[RetrievedChunk], adapter: LLMAdapter) -> dict:
    """Call the LLM with the answer schema. Returns the parsed structured dict."""
    messages: list[ChatMessage] = [
        {"role": "system", "content": SYSTEM_PROMPT_EN},
        {"role": "user", "content": f"Question: {query}\n\nContext chunks:\n{build_context_block(chunks)}"},
    ]
    raw = adapter.chat(messages, schema=ANSWER_SCHEMA)
    return json.loads(raw)


def verify_citations(llm_out: dict, chunks: list[RetrievedChunk]) -> list[Citation]:
    """Rule check (FR-02/AT-F1-02): every cited id exists in the retrieved set
    and the cited clause plausibly supports the claim. Any violation raises."""
    by_id = {c.chunk_id: c for c in chunks}
    cited_ids = llm_out.get("cited_chunk_ids", [])
    text_fa = llm_out.get("text_fa", "")
    answer_tokens = _significant_tokens(text_fa)

    citations: list[Citation] = []
    for cid in cited_ids:
        chunk = by_id.get(cid)
        if chunk is None:
            raise VerificationError(
                f"fabricated chunk_id {cid!r} not in retrieved set {sorted(by_id)}"
            )
        clause_tokens = _significant_tokens(chunk.text)
        overlap = clause_tokens & answer_tokens
        mentions_clause = f"ماده {chunk.clause_no}" in normalize_fa(text_fa)
        if len(overlap) < SUPPORT_MIN_TOKEN_OVERLAP and not mentions_clause:
            raise VerificationError(
                f"cited chunk {cid!r} does not support the claim "
                f"(overlap={sorted(overlap)[:5]})"
            )
        citations.append(_citation_for(chunk))
    return citations


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _persist_unknown(engine, asker_pid: str, question_text: str) -> str:
    """FR-04: question row (unknown) + escalation with a conversation summary.

    Escalation shares the question's q_id (BUILD-SPEC §3: one per question);
    the returned value is what Answer.escalation_id carries.
    """
    summary = MESSAGES_FA["escalation_summary_template_fa"].format(question=question_text)
    with Session(engine) as s:
        q_id = _new_id("q")
        s.add(Question(q_id=q_id, asker_pid=asker_pid, text=question_text, answer_status="unknown"))
        s.flush()  # explicit: default flush order is alphabetical (escalation < question)
        s.add(Escalation(q_id=q_id, summary=summary, status="open"))
        s.commit()
        return q_id


def _persist_answered(engine, asker_pid: str, question_text: str, text_fa: str,
                      citations: list[Citation]) -> str:
    with Session(engine) as s:
        q_id = _new_id("q")
        s.add(Question(q_id=q_id, asker_pid=asker_pid, text=question_text, answer_status="answered"))
        s.flush()  # explicit: default flush order is alphabetical (answer < question)
        s.add(AnswerRow(q_id=q_id, text_fa=text_fa,
                        citations=[c.model_dump(mode="json") for c in citations], verified=True))
        s.commit()
        return q_id


def _person_status(engine, pid: str) -> str | None:
    with Session(engine) as s:
        person = s.execute(select(Person).where(Person.pid == pid)).scalar_one_or_none()
        return person.status if person else None


def answer_question(
    question: str,
    asker_pid: str,
    engine,
    adapter: LLMAdapter,
    embedder: EmbeddingProvider,
    top_k: int | None = None,
) -> Answer:
    """Full F1 pipeline entry point: routing, retrieval, generation, verification,
    unknown/escalation, persistence."""
    app_config = load_app_config()
    normalized = normalize_fa(question)

    # --- personal-intent path (FR-05): answers from the PersonalDataSource, not policy
    if is_personal_intent(normalized, app_config):
        status = _person_status(engine, asker_pid)
        source_disabled = not app_config.get("personal_data", {}).get("enabled", True)
        from backend.rag.personal import SyntheticPersonalSource

        source = SyntheticPersonalSource(app_config) if not source_disabled and status == "formal" else _NullSource()
        # Formal staff get the (labelled, demo) balance; informal/unknown staff
        # get the refusal naming the configured contact (AT-F1-06).
        text, _ = personal_answer_for(asker_pid, source, app_config)
        _persist_answered(engine, asker_pid, question, text, [])
        return Answer(status="answered", text_fa=text, citations=[])

    # --- policy path
    chunks = retrieve(normalized, engine, embedder, top_k=top_k)

    if not chunks:
        esc_id = _persist_unknown(engine, asker_pid, question)
        return Answer(status="unknown", text_fa=MESSAGES_FA["unknown_answer"], escalation_id=esc_id)

    try:
        llm_out = generate_from_llm(normalized, chunks, adapter)
        text_fa = str(llm_out.get("text_fa", ""))
        if llm_out.get("status") == "unknown" or not text_fa.strip():
            esc_id = _persist_unknown(engine, asker_pid, question)
            return Answer(status="unknown", text_fa=MESSAGES_FA["unknown_answer"], escalation_id=esc_id)
        citations = verify_citations(llm_out, chunks)
    except (VerificationError, json.JSONDecodeError, KeyError, TypeError):
        # FR-04/AT-F1-02: fabricated or unverifiable answer -> never shown
        esc_id = _persist_unknown(engine, asker_pid, question)
        return Answer(status="unknown", text_fa=MESSAGES_FA["unknown_answer"], escalation_id=esc_id)

    _persist_answered(engine, asker_pid, question, text_fa, citations)
    return Answer(status="answered", text_fa=text_fa, citations=citations)


class _NullSource:
    """PersonalDataSource that has no record for anyone (informal path)."""

    def get_balance(self, pid: str):
        return None
