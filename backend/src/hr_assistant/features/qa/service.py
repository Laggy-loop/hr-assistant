"""QA service (BUILD-SPEC §5 steps 3-5, FR-02..FR-05): the F1 use case.

retrieve → generate (LLM, structured output, Persian text, chunk-id citations)
→ verify (domain/verification) → Answer, or «نمی‌دانم» + question row (unknown)
+ escalation with a summary (FR-04). Personal-intent questions route to the
PersonalDataSource port (FR-05) instead of policy retrieval.

The LLM is only reached through the platform adapter (privacy-scanned). The
system prompt is English, the answer text Persian (AGENTS.md language rules).
Graph orchestration (answer_graph) arrives in M6.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy.engine import Engine

from hr_assistant.core.clock import Clock
from hr_assistant.core.i18n.fa import MESSAGES_FA
from hr_assistant.core.persian_text import normalize_fa
from hr_assistant.features.qa.adapters.embeddings import EmbeddingProvider
from hr_assistant.features.qa.adapters.personal import (
    SyntheticPersonalSource,
    is_personal_intent,
    load_app_config,
    personal_answer_for,
)
from hr_assistant.features.qa.adapters.question_repo import (
    persist_answered,
    persist_unknown,
    person_status,
)
from hr_assistant.features.qa.adapters.retrieve import retrieve
from hr_assistant.features.qa.domain.entities import RetrievedChunk
from hr_assistant.features.qa.domain.verification import VerificationError, verify_citations
from hr_assistant.features.qa.ports import PersonalBalance
from hr_assistant.features.qa.schemas import Answer, Citation
from hr_assistant.platform.llm.adapter import LLMAdapter
from hr_assistant.platform.llm.types import ChatMessage

SYSTEM_PROMPT_EN = (
    "You are an HR policy assistant. Answer ONLY from the numbered context "
    "chunks provided by the user. Answer in Persian (Farsi). For every claim "
    "you make, cite the chunk id(s) that support it in cited_chunk_ids. If no "
    "chunk supports an answer, set status to 'unknown' and write exactly: "
    "«نمی‌دانم». Never invent chunk ids, never use outside knowledge."
)

ANSWER_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["answered", "unknown"]},
        "text_fa": {"type": "string"},
        "cited_chunk_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["status", "text_fa", "cited_chunk_ids"],
}


class _NullSource:
    """PersonalDataSource that has no record for anyone (informal path)."""

    def get_balance(self, pid: str) -> PersonalBalance | None:
        return None


def personal_answer_text(engine: Engine, asker_pid: str, question: str) -> str:
    """Personal path step (FR-05): answer from the PersonalDataSource port.

    Shared by `answer_question` and the answer graph's `respond` node
    (single source of truth — FR-GRAPH-01). Intent matching is done by the
    caller (route node / answer_question) on the normalized text."""
    app_config = load_app_config()
    status = person_status(engine, asker_pid)
    source_disabled = not app_config.get("personal_data", {}).get("enabled", True)
    source = (
        SyntheticPersonalSource(app_config)
        if not source_disabled and status == "formal"
        else _NullSource()
    )
    return personal_answer_for(asker_pid, source, app_config)


def build_context_block(chunks: list[RetrievedChunk]) -> str:
    lines = [
        f"[{c.chunk_id}] (doc: {c.doc_title}, ماده {c.clause_no}, version {c.version})\n{c.text}"
        for c in chunks
    ]
    return "\n\n".join(lines)


def generate_from_llm(query: str, chunks: list[RetrievedChunk], adapter: LLMAdapter) -> dict:
    """Call the LLM with the answer schema. Returns the parsed structured dict."""
    messages: list[ChatMessage] = [
        {"role": "system", "content": SYSTEM_PROMPT_EN},
        {
            "role": "user",
            "content": f"Question: {query}\n\nContext chunks:\n{build_context_block(chunks)}",
        },
    ]
    raw = adapter.chat(messages, schema=ANSWER_SCHEMA)
    return json.loads(raw)


def _citation(chunk: RetrievedChunk) -> Citation:
    return Citation(
        chunk_id=chunk.chunk_id,
        doc_id=chunk.doc_id,
        doc_title=chunk.doc_title,
        clause_no=chunk.clause_no,
        version=chunk.version,
        category=chunk.category,
        effective_date=chunk.effective_date,
    )


def answer_question(
    question: str,
    asker_pid: str,
    engine: Engine,
    adapter: LLMAdapter,
    embedder: EmbeddingProvider,
    clock: Clock | None = None,
    top_k: int | None = None,
) -> Answer:
    """Full F1 pipeline entry point: routing, retrieval, generation, verification,
    unknown/escalation, persistence."""
    clock = clock or _SystemClockAdapter()
    now = clock.now()
    app_config = load_app_config()
    normalized = normalize_fa(question)

    # --- personal-intent path (FR-05): answers from the PersonalDataSource, not policy
    if is_personal_intent(normalized, app_config):
        text = personal_answer_text(engine, asker_pid, question)
        persist_answered(engine, asker_pid, question, text, [], now)
        return Answer(status="answered", text_fa=text, citations=[])

    # --- policy path
    chunks = retrieve(normalized, engine, embedder, top_k=top_k)

    if not chunks:
        esc_id = persist_unknown(engine, asker_pid, question, now)
        return Answer(status="unknown", text_fa=MESSAGES_FA["unknown_answer"], escalation_id=esc_id)

    try:
        llm_out = generate_from_llm(normalized, chunks, adapter)
        text_fa = str(llm_out.get("text_fa", ""))
        if llm_out.get("status") == "unknown" or not text_fa.strip():
            esc_id = persist_unknown(engine, asker_pid, question, now)
            return Answer(
                status="unknown", text_fa=MESSAGES_FA["unknown_answer"], escalation_id=esc_id
            )
        verified = verify_citations(llm_out, chunks)
        citations = [_citation(c) for c in verified]
    except (VerificationError, json.JSONDecodeError, KeyError, TypeError):
        # FR-04/AT-F1-02: fabricated or unverifiable answer -> never shown
        esc_id = persist_unknown(engine, asker_pid, question, now)
        return Answer(status="unknown", text_fa=MESSAGES_FA["unknown_answer"], escalation_id=esc_id)

    persist_answered(engine, asker_pid, question, text_fa, citations, now)
    return Answer(status="answered", text_fa=text_fa, citations=citations)


class _SystemClockAdapter:  # default when the caller injects no Clock
    """Default clock when the caller injects none (API wiring passes a real Clock)."""

    def now(self) -> datetime:
        return datetime.now(UTC)
