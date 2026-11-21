"""Answer graph (M6, BUILD-SPEC §7 graph 1): retrieve → generate → verify →
answer | escalate, as a fixed LangGraph graph.

Nodes delegate to the SAME step functions the plain-function pipeline uses
(single source of truth for behavior); the graph adds checkpointed
resumability and an explicit, testable structure. Dependencies are injected
closures - no globals, no hidden config (PLATFORM-STANDARDS §4).
"""

from __future__ import annotations

import json
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.engine import Engine

from hr_assistant.core.i18n.fa import MESSAGES_FA
from hr_assistant.features.qa.adapters.question_repo import (
    persist_answered,
    persist_unknown,
)
from hr_assistant.features.qa.adapters.retrieve import retrieve
from hr_assistant.features.qa.schemas import Citation
from hr_assistant.features.qa.service import generate_from_llm


class AnswerGraphState(TypedDict, total=False):
    question: str
    asker_pid: str
    chunks: list  # RetrievedChunk objects (checkpoint serializer pickles them)
    llm_out: dict
    answer: dict[str, Any]


def build_answer_graph(
    engine: Engine,
    adapter: Any,
    embedder: Any,
    clock: Any | None = None,
    top_k: int | None = None,
    checkpointer: Any | None = None,
) -> Any:
    """Compile the answer graph over the injected dependencies."""

    def retrieve_node(state: AnswerGraphState) -> dict[str, Any]:
        from hr_assistant.core.persian_text import normalize_fa
        from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider

        chunks = retrieve(
            normalize_fa(state["question"]), engine, get_embedding_provider(), top_k=top_k
        )
        return {"chunks": list(chunks)}

    def generate_node(state: AnswerGraphState) -> dict[str, Any]:
        from hr_assistant.core.persian_text import normalize_fa

        llm_out = generate_from_llm(normalize_fa(state["question"]), state["chunks"], adapter)
        return {"llm_out": llm_out}

    def verify_respond_node(state: AnswerGraphState) -> dict[str, Any]:
        from datetime import UTC, datetime

        from hr_assistant.features.qa.domain.verification import (
            VerificationError,
            verify_citations,
        )

        now = clock.now() if clock is not None else datetime.now(UTC)
        llm_out = state.get("llm_out", {})
        chunks = state.get("chunks", [])
        text_fa = str(llm_out.get("text_fa", ""))
        try:
            if llm_out.get("status") == "unknown" or not text_fa.strip():
                q_id = persist_unknown(engine, state["asker_pid"], state["question"], now)
                return {
                    "answer": {
                        "status": "unknown",
                        "text_fa": MESSAGES_FA["unknown_answer"],
                        "citations": [],
                        "escalation_id": q_id,
                    }
                }
            verified = verify_citations(llm_out, chunks)
            citations = [
                Citation(
                    chunk_id=c.chunk_id,
                    doc_id=c.doc_id,
                    doc_title=c.doc_title,
                    clause_no=c.clause_no,
                    version=c.version,
                    category=c.category,
                    effective_date=c.effective_date,
                )
                for c in verified
            ]
            persist_answered(engine, state["asker_pid"], state["question"], text_fa, citations, now)
            return {
                "answer": {
                    "status": "answered",
                    "text_fa": text_fa,
                    "citations": [c.model_dump(mode="json") for c in citations],
                    "escalation_id": None,
                }
            }
        except (VerificationError, json.JSONDecodeError, KeyError, TypeError):
            q_id = persist_unknown(engine, state["asker_pid"], state["question"], now)
            return {
                "answer": {
                    "status": "unknown",
                    "text_fa": MESSAGES_FA["unknown_answer"],
                    "citations": [],
                    "escalation_id": q_id,
                }
            }

    builder = StateGraph(AnswerGraphState)
    builder.add_node("retrieve", retrieve_node)
    builder.add_node("generate", generate_node)
    builder.add_node("verify_respond", verify_respond_node)
    builder.add_edge(START, "retrieve")
    builder.add_edge("retrieve", "generate")
    builder.add_edge("generate", "verify_respond")
    builder.add_edge("verify_respond", END)
    return builder.compile(checkpointer=checkpointer)


def run_answer_graph(
    question: str,
    asker_pid: str,
    engine: Engine,
    adapter: Any,
    embedder: Any,
    clock: Any | None = None,
    thread_id: str | None = None,
    checkpointer: Any | None = None,
) -> dict[str, Any]:
    """Invoke the compiled answer graph (checkpointed when a checkpointer is given)."""
    graph = build_answer_graph(engine, adapter, embedder, clock=clock, checkpointer=checkpointer)
    config = {"configurable": {"thread_id": thread_id or f"qa-{asker_pid}-{question[:32]}"}}
    result = graph.invoke({"question": question, "asker_pid": asker_pid}, config)
    return result["answer"]
