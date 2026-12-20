"""Answer graph (SRS v0.2.2 §3 + §6 + §7, FR-GRAPH-01..07): the fixed graph on
the API path — no free agent loop.

    START → guard_input → route ─┬─ personal → respond
                                 ├─ out_of_scope → unknown_escalate
                                 └─ policy → retrieve → gate_retrieval
    gate_retrieval ─┬─ weak → unknown_escalate
                    └─ ok → generate → verify → grounding_check
    grounding_check ─┬─ pass → guard_output → respond
                     └─ fail → unknown_escalate

Defense layers (§6.2): 1 scope classifier (fail-open) → 2 retrieval gate
(dense score + lexical overlap) → 3 grounded generation (claims schema) →
4 grounding judge (exact-quote arbiter) → 5 numbers/dates check. §7 text
guardrails run in guard_input / guard_output (pure functions + config).

FR-GRAPH-05 (D3/D5): LLM* errors are NOT swallowed — the graph ends in an
llm_error state (question persisted with reason `llm_error`) and
`run_answer_graph` re-raises the typed AppError. Only grounding/guard
failures become «نمی‌دانم».

Every node appends {node, ms, outcome} to state["trace"] (→ question.trace,
FR-GRAPH-06). Dependencies are injected closures — no globals.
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
from hr_assistant.features.qa.prompts import PROMPT_VERSION
from hr_assistant.features.qa.schemas import Citation
from hr_assistant.features.qa.service import (
    classify_scope,
    generate_from_llm,
    judge_grounding,
    personal_answer_text,
)
from hr_assistant.platform.llm.adapter import PrivacyViolationError


class AnswerGraphState(TypedDict, total=False):
    raw_question: str  # original user text (persisted as-is)
    question: str  # normalized + guardrails-applied by guard_input
    asker_pid: str
    asker_role: str  # kb_access category filter (SRS §4.2)
    conversation_id: str
    route: str  # personal | policy | out_of_scope
    refuse_reason: str  # injection | other_person | length (FR-GR-*)
    gate: str  # ok | weak
    grounding: dict  # judgments + numbers verdict (§6.2.4/5)
    llm_meta: dict  # {model, latency_ms, prompt_version} (§7.3)
    final_text: str  # sanitized answer text (guard_output)
    chunks: list  # RetrievedChunk objects (checkpoint serializer pickles them)
    llm_out: dict
    verified_chunks: list
    answer: dict[str, Any]
    q_id: str  # set by respond (persisted question id)
    reason: str  # escalation reason code (section 6.3), surfaced in response meta
    error: dict  # serialized AppError {code, title, status, detail} (FR-GRAPH-05)
    trace: list  # [{node, ms, outcome}] -> question.trace (FR-GRAPH-06)


# --- escalation reason codes (SRS §6.3 + FR-GR-03) ------------------------------

REASON_OUT_OF_SCOPE = "out_of_scope"
REASON_WEAK_RETRIEVAL = "weak_retrieval"
REASON_UNGROUNDED = "ungrounded"
REASON_LLM_ERROR = "llm_error"
REASON_INJECTION = "injection"
REASON_OTHER_PERSON = "other_person"
REASON_LENGTH = "length"
# a registered display name in the question: it must never reach a model
# (AGENTS.md hard rule 6) - refused before any LLM call
REASON_PERSON_NAME = "person_name"

_GUARD_REFUSALS = (REASON_INJECTION, REASON_OTHER_PERSON, REASON_LENGTH, REASON_PERSON_NAME)


def _llm_error_class(code: str) -> type[AppError]:
    from hr_assistant.platform.llm.errors import (
        LLMAuthError,
        LLMBadOutput,
        LLMModelNotFound,
        LLMPrivacyViolation,
        LLMQuotaExceeded,
        LLMRateLimited,
        LLMTimeout,
        LLMUnavailable,
    )

    classes = {
        LLMAuthError.code: LLMAuthError,
        LLMModelNotFound.code: LLMModelNotFound,
        LLMRateLimited.code: LLMRateLimited,
        LLMQuotaExceeded.code: LLMQuotaExceeded,
        LLMTimeout.code: LLMTimeout,
        LLMUnavailable.code: LLMUnavailable,
        LLMBadOutput.code: LLMBadOutput,
        LLMPrivacyViolation.code: LLMPrivacyViolation,
    }
    return classes.get(code, LLMUnavailable)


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
            grounding=state.get("grounding"),
            llm_model=(state.get("llm_meta") or {}).get("model"),
            llm_latency_ms=(state.get("llm_meta") or {}).get("latency_ms"),
            prompt_version=(state.get("llm_meta") or {}).get("prompt_version"),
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
        """§7.1 (FR-GR-01..05): length, PII redaction, injection, other-person,
        then the identity registry: a known display name never reaches a model."""
        from hr_assistant.core.persian_text import normalize_fa
        from hr_assistant.features.qa.domain.guardrails import check_input

        raw = state.get("raw_question") or state.get("question", "")
        normalized = normalize_fa(raw)
        updates: dict[str, Any] = {"raw_question": raw}
        guard = check_input(normalized)
        if not guard.ok:
            reason = guard.refusal or REASON_LENGTH
            updates["_outcome"] = reason
            updates["route"] = "out_of_scope"
            updates["refuse_reason"] = reason
            return updates
        registry = getattr(adapter, "registry", None)
        if registry is not None and registry.violations_in(raw):
            updates["_outcome"] = REASON_PERSON_NAME
            updates["route"] = "out_of_scope"
            updates["refuse_reason"] = REASON_PERSON_NAME
            return updates
        # FR-GR-02: redacted text is ALL the LLM/persistence ever sees
        updates["question"] = guard.redacted_text
        return updates

    def route(state: AnswerGraphState) -> dict[str, Any]:
        from hr_assistant.features.qa.adapters.personal import (
            is_personal_intent,
            load_app_config,
        )

        if state.get("refuse_reason"):
            return {"_outcome": state["refuse_reason"]}
        # §6.2.1 layer 1: scope classifier (fails open)
        verdict = classify_scope(state["question"], adapter)
        if not verdict["in_scope"]:
            return {
                "route": "out_of_scope",
                "_outcome": f"out_of_scope:{verdict['reason'][:40]}",
            }
        target = (
            "personal" if is_personal_intent(state["question"], load_app_config()) else "policy"
        )
        return {"route": target, "_outcome": target}

    def retrieve_node(state: AnswerGraphState) -> dict[str, Any]:
        chunks = retrieve(
            state["question"], engine, embedder, top_k=top_k, role=state.get("asker_role")
        )
        return {"chunks": list(chunks), "_outcome": f"{len(chunks)}-chunks"}

    def gate_retrieval(state: AnswerGraphState) -> dict[str, Any]:
        """§6.2.2 layer 2: top-1 dense cosine ≥ threshold AND lexical overlap."""
        from hr_assistant.features.qa.adapters.retrieve import load_retrieval_config

        gate_cfg = load_retrieval_config().get("gate", {}) or {}
        chunks = state.get("chunks", [])
        gate = "ok"
        if gate_cfg.get("enabled", True):
            if not chunks:
                gate = "weak"
            else:
                min_dense = float(gate_cfg.get("min_dense_score", 0.80))
                top1 = max((c.dense_sim or 0.0) for c in chunks)
                if top1 < min_dense:
                    gate = "weak"
                elif gate_cfg.get("require_lexical_overlap", True) and not any(
                    c.lex_rank is not None for c in chunks
                ):
                    gate = "weak"
        return {"gate": gate, "_outcome": gate}

    def generate_node(state: AnswerGraphState) -> dict[str, Any]:
        # FR-GRAPH-05 (D3/D5): LLM* errors are captured, NOT swallowed.
        started = time.perf_counter()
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
        except PrivacyViolationError as exc:
            # AGENTS.md rule 6, last line of defence: a display name reached the
            # adapter (e.g. inside a retrieved chunk) and the provider was NOT
            # contacted. Surfaced as a typed problem, never a bare 500.
            from hr_assistant.platform.llm.errors import LLMPrivacyViolation

            return {
                "error": {
                    "code": LLMPrivacyViolation.code,
                    "title": LLMPrivacyViolation.title,
                    "status": LLMPrivacyViolation.status,
                    "detail": str(exc)[:200],
                },
                "_outcome": LLMPrivacyViolation.code,
            }
        llm_meta = {
            "model": getattr(getattr(adapter, "_provider", None), "model", None)
            or getattr(adapter, "provider_name", "unknown"),
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "prompt_version": PROMPT_VERSION,
        }
        return {
            "llm_out": llm_out,
            "llm_meta": llm_meta,
            "_outcome": str(llm_out.get("status", "unknown")),
        }

    def verify_node(state: AnswerGraphState) -> dict[str, Any]:
        from hr_assistant.features.qa.domain.verification import verify_citations

        llm_out = state.get("llm_out", {})
        try:
            verified = verify_citations(llm_out, state.get("chunks", []))
        except Exception as exc:  # noqa: BLE001 - lexical pre-filter: can pass, never fail
            return {"verified_chunks": [], "_outcome": f"verify-prefilter:{type(exc).__name__}"}
        return {"verified_chunks": list(verified), "_outcome": f"{len(verified)}-supported"}

    def grounding_check(state: AnswerGraphState) -> dict[str, Any]:
        """§6.2.4 layer 4 (LLM judge + exact-quote) + §6.2.5 numbers check."""
        from hr_assistant.features.qa.domain.verification import numbers_supported

        llm_out = state.get("llm_out", {})
        text_fa = str(llm_out.get("text_fa", ""))
        claims = llm_out.get("claims", [])
        judgments = judge_grounding(claims, state.get("chunks", []), adapter)

        unsupported = [j for j in judgments if not (j["supported"] and j["quote_ok"])]
        numbers_ok = numbers_supported(
            text_fa, state.get("verified_chunks") or state.get("chunks", [])
        )
        model_says_answered = llm_out.get("status") == "answered" and bool(text_fa.strip())
        lexical_ok = bool(state.get("verified_chunks"))

        passed = model_says_answered and lexical_ok and not unsupported and numbers_ok
        verdict = "pass" if passed else "fail"
        return {
            "grounding": {
                "verdict": verdict,
                "judgments": judgments,
                "numbers_ok": numbers_ok,
                "model_says_answered": model_says_answered,
                "lexical_ok": lexical_ok,
            },
            "_outcome": verdict,
        }

    def guard_output(state: AnswerGraphState) -> dict[str, Any]:
        """§7.2 (FR-GR-06..11) over the final answer text."""
        from hr_assistant.features.qa.domain.guardrails import check_output

        llm_out = state.get("llm_out", {})
        result = check_output(str(llm_out.get("text_fa", "")))
        if not result["ok"]:
            return {"_outcome": f"guard-output:{result['reasons'][:2]}"}
        return {
            "final_text": result["sanitized_fa"],
            "_outcome": ",".join(result["reasons"]) or "ok",
        }

    def respond(state: AnswerGraphState) -> dict[str, Any]:
        raw = state.get("raw_question") or state.get("question", "")
        meta_kwargs: dict[str, Any] = {
            "trace": state.get("trace", []),
            "conversation_id": state.get("conversation_id"),
            "grounding": state.get("grounding"),
            "llm_model": (state.get("llm_meta") or {}).get("model"),
            "llm_latency_ms": (state.get("llm_meta") or {}).get("latency_ms"),
            "prompt_version": (state.get("llm_meta") or {}).get("prompt_version"),
        }
        if state.get("route") == "personal":
            text = personal_answer_text(engine, state["asker_pid"], state["question"])
            q_id = persist_answered(
                engine,
                state["asker_pid"],
                raw,
                text,
                [],
                _now(),
                **meta_kwargs,  # type: ignore[arg-type]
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
        text_fa = state.get("final_text") or str(state.get("llm_out", {}).get("text_fa", ""))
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
            **meta_kwargs,  # type: ignore[arg-type]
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
        reason = state.get("refuse_reason")
        if not reason:
            reason = (
                REASON_OUT_OF_SCOPE
                if state.get("route") == "out_of_scope"
                else (REASON_WEAK_RETRIEVAL if state.get("gate") == "weak" else REASON_UNGROUNDED)
            )
        updates = _persist_unknown(state, reason)
        updates["reason"] = reason
        updates["_outcome"] = reason
        return updates

    def llm_error(state: AnswerGraphState) -> dict[str, Any]:
        # FR-GRAPH-05: persist with reason llm_error; run_answer_graph raises.
        updates = _persist_unknown(state, REASON_LLM_ERROR)
        updates["reason"] = REASON_LLM_ERROR
        updates["_outcome"] = REASON_LLM_ERROR
        return updates

    # --- edges (§3 fixed topology) ------------------------------------------------

    def _after_route(state: AnswerGraphState) -> str:
        if state.get("refuse_reason") or state.get("route") == "out_of_scope":
            return "unknown_escalate"
        return "respond" if state.get("route") == "personal" else "retrieve"

    def _after_gate(state: AnswerGraphState) -> str:
        return "unknown_escalate" if state.get("gate") == "weak" else "generate"

    def _after_generate(state: AnswerGraphState) -> str:
        return "llm_error" if state.get("error") else "verify"

    def _after_grounding(state: AnswerGraphState) -> str:
        verdict = (state.get("grounding") or {}).get("verdict")
        return "guard_output" if verdict == "pass" else "unknown_escalate"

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
    asker_role: str | None = None,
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
            "asker_role": asker_role,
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
        "reason": result.get("reason"),
        "llm": (result.get("llm_meta") or {}).get("model"),
    }
