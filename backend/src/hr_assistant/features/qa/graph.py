"""Answer graph (SRS v0.2.2 §3, FR-GRAPH-01..07): the fixed graph on the API
path — no free agent loop.

    START → guard_input → route ─┬─ personal → respond
                                 ├─ out_of_scope → unknown_escalate
                                 └─ policy → retrieve → gate_retrieval
    gate_retrieval ─┬─ weak → unknown_escalate
                    └─ ok → generate → verify → grounding_check
    grounding_check ─┬─ pass → guard_output → respond
                     └─ fail → unknown_escalate

Fixes D3/D5 (FR-GRAPH-05): LLM* errors are NOT swallowed — the graph ends in
an llm_error state (question persisted with reason `llm_error`) and
`run_answer_graph` re-raises the typed AppError so the API returns the mapped
problem response. Only grounding failures become «نمی‌دانم».

Nodes delegate to the SAME step functions the plain-function pipeline uses
(single source of truth; FR-GRAPH-01 keeps `answer_question` as the step
library). Every node appends {node, ms, outcome} to state["trace"], which is
persisted to question.trace (migration 0006) for the Test Console.
Dependencies are injected closures — no globals, no hidden config.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.engine import Engine

from hr_assistant.core.errors import AppError
from hr_assistant.core.i18n.fa import MESSAGES_FA
from hr_assistant.features.qa.adapters.question_repo import (
    persist_answered,
    persist_unknown,
)
from hr_assistant.features.qa.adapters.retrieve import retrieve
from hr_assistant.features.qa.schemas import Citation
from hr_assistant.features.qa.service import generate_from_llm, personal_answer_text


class AnswerGraphState(TypedDict, total=False):
    raw_question: str  # original user text (persisted as-is)
    question: str  # normalized by guard_input
    asker_pid: str
    conversation_id: str
    route: str  # personal | policy | out_of_scope
    gate: str  # ok | weak
    grounding: str  # pass | fail
    chunks: list  # RetrievedChunk objects (checkpoint serializer pickles them)
    llm_out: dict
    verified_chunks: list
    answer: dict[str, Any]
    q_id: str  # set by respond (persisted question id, FR-GRAPH-06)
    error: dict  # serialized AppError {code, title, status, detail} (FR-GRAPH-05)
    trace: list  # [{node, ms, outcome}] -> question.trace (FR-GRAPH-06)


# --- escalation reason codes (SRS §6.3) -----------------------------------------

REASON_OUT_OF_SCOPE = "out_of_scope"
REASON_WEAK_RETRIEVAL = "weak_retrieval"
REASON_UNGROUNDED = "ungrounded"
REASON_LLM_ERROR = "llm_error"

_LLM_ERROR_CLASSES: dict[str, type[AppError]] = {}  # filled lazily (platform import)


def _llm_error_class(code: str) -> type[AppError]:
    from hr_assistant.platform.llm.errors import (
        LLMAuthError,
        LLMBadOutput,
        LLMModelNotFound,
        LLMRateLimited,
        LLMTimeout,
        LLMUnavailable,
    )

    global _LLM_ERROR_CLASSES
    if not _LLM_ERROR_CLASSES:
        _LLM_ERROR_CLASSES = {
            LLMAuthError.code: LLMAuthError,
            LLMModelNotFound.code: LLMModelNotFound,
            LLMRateLimited.code: LLMRateLimited,
            LLMTimeout.code: LLMTimeout,
            LLMUnavailable.code: LLMUnavailable,
            LLMBadOutput.code: LLMBadOutput,
        }
    return _LLM_ERROR_CLASSES.get(code, LLMUnavailable)


def _traced(name: str, fn: Callable[[AnswerGraphState], dict[str, Any]]) -> Callable:
    """Wrap a node: measure ms, append {node, ms, outcome} to the trace.

    The wrapped node reports its outcome under the private key `_outcome`;
    the wrapper pops it so it never reaches the state.
    """

    def wrapped(state: AnswerGraphState) -> dict[str, Any]:
        start = time.perf_counter()
        updates = fn(state) or {}
        outcome = str(updates.pop("_outcome", "ok"))
        ms = int((time.perf_counter() - start) * 1000)
        updates["trace"] = [*state.get("trace", []), {"node": name, "ms": ms, "outcome": outcome}]
        return updates

    wrapped.__name__ = f"traced_{name}"
    return wrapped


def build_answer_graph(
    engine: Engine,
    adapter: Any,
    embedder: Any,
    clock: Any | None = None,
    top_k: int | None = None,
    checkpointer: Any | None = None,
) -> Any:
    """Compile the §3 answer graph over the injected dependencies."""

    def _now() -> Any:
        from datetime import UTC, datetime

        return clock.now() if clock is not None else datetime.now(UTC)

    def _persist_unknown(state: AnswerGraphState, reason: str) -> dict[str, Any]:
        esc_id = persist_unknown(
            engine,
            state["asker_pid"],
            state.get("raw_question") or state.get("question", ""),
            _now(),
            reason=reason,
            trace=state.get("trace", []),
            conversation_id=state.get("conversation_id"),
        )
        return {
            "answer": {
                "status": "unknown",
                "text_fa": MESSAGES_FA["unknown_answer"],
                "citations": [],
                "escalation_id": esc_id,
            },
            "q_id": esc_id,
        }

    # --- nodes ------------------------------------------------------------------

    def guard_input(state: AnswerGraphState) -> dict[str, Any]:
        from hr_assistant.core.persian_text import normalize_fa

        # run_answer_graph sends raw_question; direct graph.invoke (tests,
        # eval) may pass the legacy "question" key — accept both.
        raw = state.get("raw_question") or state.get("question", "")
        normalized = normalize_fa(raw)
        updates: dict[str, Any] = {"raw_question": raw, "question": normalized}
        if not normalized.strip():
            updates["_outcome"] = "empty"
            updates["route"] = "out_of_scope"
        return updates

    def route(state: AnswerGraphState) -> dict[str, Any]:
        from hr_assistant.features.qa.adapters.personal import (
            is_personal_intent,
            load_app_config,
        )

        if state.get("route") == "out_of_scope":
            return {"_outcome": "out_of_scope"}
        target = (
            "personal" if is_personal_intent(state["question"], load_app_config()) else "policy"
        )
        return {"route": target, "_outcome": target}

    def retrieve_node(state: AnswerGraphState) -> dict[str, Any]:
        chunks = retrieve(state["question"], engine, embedder, top_k=top_k)
        return {"chunks": list(chunks), "_outcome": f"{len(chunks)}-chunks"}

    def gate_retrieval(state: AnswerGraphState) -> dict[str, Any]:
        # M6.2 gate: at least one retrieved chunk. The §6.2.2 dense-score +
        # dense∩lexical gate arrives with the M6.4 retrieval gate.
        gate = "ok" if state.get("chunks") else "weak"
        return {"gate": gate, "_outcome": gate}

    def generate_node(state: AnswerGraphState) -> dict[str, Any]:
        # FR-GRAPH-05 (D3/D5): LLM* errors are captured, NOT swallowed. The
        # conditional edge sends the run to llm_error which persists the
        # question and lets run_answer_graph re-raise the typed error.
        try:
            llm_out = generate_from_llm(state["question"], state["chunks"], adapter)
        except AppError as exc:
            return {
                "error": {
                    "code": exc.code,
                    "title": exc.title,
                    "status": exc.status,
                    "detail": exc.detail,
                },
                "_outcome": exc.code,
            }
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            return {
                "error": {
                    "code": "llm_bad_output",
                    "title": str(exc)[:200],
                    "status": 502,
                    "detail": str(exc)[:200],
                },
                "_outcome": "llm_bad_output",
            }
        return {"llm_out": llm_out, "_outcome": str(llm_out.get("status", "unknown"))}

    def verify_node(state: AnswerGraphState) -> dict[str, Any]:
        from hr_assistant.features.qa.domain.verification import verify_citations

        llm_out = state.get("llm_out", {})
        try:
            verified = verify_citations(llm_out, state.get("chunks", []))
        except Exception as exc:  # noqa: BLE001 - any verification failure = ungrounded
            return {"verified_chunks": [], "_outcome": f"verify-error:{type(exc).__name__}"}
        return {"verified_chunks": list(verified), "_outcome": f"{len(verified)}-supported"}

    def grounding_check(state: AnswerGraphState) -> dict[str, Any]:
        llm_out = state.get("llm_out", {})
        text_fa = str(llm_out.get("text_fa", ""))
        # M6.2 grounding rule: model says answered AND at least one cited chunk
        # verified. The §6.2.4 LLM judge (claims + exact-quote check) arrives
        # in M6.4 and hardens this pre-filter.
        passed = (
            llm_out.get("status") == "answered"
            and bool(text_fa.strip())
            and bool(state.get("verified_chunks"))
        )
        verdict = "pass" if passed else "fail"
        return {"grounding": verdict, "_outcome": verdict}

    def guard_output(state: AnswerGraphState) -> dict[str, Any]:
        # M6.2: pass-through; §7 text guardrails (injection / PII / language)
        # are wired here in M6.4.
        return {"_outcome": "ok"}

    def respond(state: AnswerGraphState) -> dict[str, Any]:
        raw = state.get("raw_question") or state.get("question", "")
        if state.get("route") == "personal":
            text = personal_answer_text(engine, state["asker_pid"], state["question"])
            q_id = persist_answered(
                engine,
                state["asker_pid"],
                raw,
                text,
                [],
                _now(),
                trace=state.get("trace", []),
                conversation_id=state.get("conversation_id"),
            )
            return {
                "answer": {
                    "status": "answered",
                    "text_fa": text,
                    "citations": [],
                    "escalation_id": None,
                },
                "q_id": q_id,
                "_outcome": "personal-answered",
            }
        llm_out = state.get("llm_out", {})
        text_fa = str(llm_out.get("text_fa", ""))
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
            for c in state.get("verified_chunks", [])
        ]
        q_id = persist_answered(
            engine,
            state["asker_pid"],
            raw,
            text_fa,
            citations,
            _now(),
            trace=state.get("trace", []),
            conversation_id=state.get("conversation_id"),
        )
        return {
            "answer": {
                "status": "answered",
                "text_fa": text_fa,
                "citations": [c.model_dump(mode="json") for c in citations],
                "escalation_id": None,
            },
            "q_id": q_id,
            "_outcome": "answered",
        }

    def unknown_escalate(state: AnswerGraphState) -> dict[str, Any]:
        reason = (
            REASON_OUT_OF_SCOPE
            if state.get("route") == "out_of_scope"
            else (REASON_WEAK_RETRIEVAL if state.get("gate") == "weak" else REASON_UNGROUNDED)
        )
        updates = _persist_unknown(state, reason)
        updates["_outcome"] = reason
        return updates

    def llm_error(state: AnswerGraphState) -> dict[str, Any]:
        # FR-GRAPH-05: persist with reason llm_error; run_answer_graph raises.
        updates = _persist_unknown(state, REASON_LLM_ERROR)
        updates["_outcome"] = REASON_LLM_ERROR
        return updates

    # --- edges (§3 fixed topology) ------------------------------------------------

    def _after_route(state: AnswerGraphState) -> str:
        return {
            "personal": "respond",
            "out_of_scope": "unknown_escalate",
        }.get(state.get("route", "policy"), "retrieve")

    def _after_gate(state: AnswerGraphState) -> str:
        return "unknown_escalate" if state.get("gate") == "weak" else "generate"

    def _after_generate(state: AnswerGraphState) -> str:
        return "llm_error" if state.get("error") else "verify"

    def _after_grounding(state: AnswerGraphState) -> str:
        return "guard_output" if state.get("grounding") == "pass" else "unknown_escalate"

    builder = StateGraph(AnswerGraphState)
    builder.add_node("guard_input", _traced("guard_input", guard_input))
    builder.add_node("route", _traced("route", route))
    builder.add_node("retrieve", _traced("retrieve", retrieve_node))
    builder.add_node("gate_retrieval", _traced("gate_retrieval", gate_retrieval))
    builder.add_node("generate", _traced("generate", generate_node))
    builder.add_node("verify", _traced("verify", verify_node))
    builder.add_node("grounding_check", _traced("grounding_check", grounding_check))
    builder.add_node("guard_output", _traced("guard_output", guard_output))
    builder.add_node("respond", _traced("respond", respond))
    builder.add_node("unknown_escalate", _traced("unknown_escalate", unknown_escalate))
    builder.add_node("llm_error", _traced("llm_error", llm_error))

    builder.add_edge(START, "guard_input")
    builder.add_edge("guard_input", "route")
    builder.add_conditional_edges("route", _after_route)
    builder.add_edge("retrieve", "gate_retrieval")
    builder.add_conditional_edges("gate_retrieval", _after_gate)
    builder.add_conditional_edges("generate", _after_generate)
    builder.add_edge("verify", "grounding_check")
    builder.add_conditional_edges("grounding_check", _after_grounding)
    builder.add_edge("guard_output", "respond")
    builder.add_edge("respond", END)
    builder.add_edge("unknown_escalate", END)
    builder.add_edge("llm_error", END)
    return builder.compile(checkpointer=checkpointer)


def run_answer_graph(
    question: str,
    asker_pid: str,
    engine: Engine,
    adapter: Any,
    embedder: Any,
    clock: Any | None = None,
    conversation_id: str | None = None,
    thread_id: str | None = None,
    checkpointer: Any | None = None,
) -> dict[str, Any]:
    """Invoke the compiled §3 graph.

    Returns {answer, q_id, conversation_id, trace}. FR-GRAPH-05: when the run
    ended in llm_error, the typed AppError is re-raised (the question was
    already persisted with reason llm_error) so the API maps it to a problem
    response — an LLM outage is never shown as «نمی‌دانم».
    """
    conversation_id = conversation_id or str(uuid.uuid4())
    graph = build_answer_graph(engine, adapter, embedder, clock=clock, checkpointer=checkpointer)
    config = {"configurable": {"thread_id": thread_id or f"qa:{asker_pid}:{conversation_id}"}}
    result = graph.invoke(
        {
            "raw_question": question,
            "asker_pid": asker_pid,
            "conversation_id": conversation_id,
            "trace": [],
        },
        config,
    )
    trace = result.get("trace", [])
    q_id = result.get("q_id")
    if q_id:
        # FR-GRAPH-06: overwrite with the complete trace (nodes persist before
        # the tracing wrapper appends the final node's own entry).
        from hr_assistant.features.qa.adapters.question_repo import update_trace

        update_trace(engine, q_id, trace)
    if result.get("error"):
        error = result["error"]
        exc_class = _llm_error_class(str(error.get("code", "")))
        raise exc_class(str(error.get("detail", "")))
    return {
        "answer": result.get("answer", {}),
        "q_id": q_id,
        "conversation_id": conversation_id,
        "trace": trace,
    }
