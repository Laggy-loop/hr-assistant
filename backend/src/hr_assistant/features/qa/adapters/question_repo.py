"""Question/answer persistence adapter (FR-04, FR-05 persistence)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hr_assistant.core.i18n.fa import MESSAGES_FA
from hr_assistant.features.qa.schemas import Citation

# Ids: prefixed UUID strings (PLATFORM-STANDARDS §3); never expose numeric ids.


def new_question_id() -> str:
    return f"q-{uuid.uuid4().hex[:12]}"


def persist_unknown(
    engine: Engine,
    asker_pid: str,
    question_text: str,
    now: datetime,
    reason: str | None = None,
    trace: list | None = None,
    conversation_id: str | None = None,
    grounding: dict | None = None,
    llm_model: str | None = None,
    llm_latency_ms: int | None = None,
    prompt_version: str | None = None,
) -> str:
    """FR-04: question row (unknown) + escalation with a conversation summary.

    Escalation shares the question's q_id (BUILD-SPEC §3: one per question);
    the returned value is what Answer.escalation_id carries.

    `reason` is the §6.3 code (out_of_scope | weak_retrieval | ungrounded |
    llm_error); `trace`/`conversation_id` persist the graph run (FR-GRAPH-04/06).
    """
    from hr_assistant.platform.db.models import Escalation, Question

    summary = MESSAGES_FA["escalation_summary_template_fa"].format(question=question_text)
    with Session(engine) as s:
        q_id = new_question_id()
        s.add(
            Question(
                q_id=q_id,
                asker_pid=asker_pid,
                text=question_text,
                answer_status="unknown",
                created_at=now,
                conversation_id=conversation_id,
                trace=trace,
                grounding=grounding,
                llm_model=llm_model,
                llm_latency_ms=llm_latency_ms,
                prompt_version=prompt_version,
            )
        )
        s.flush()  # explicit: default flush order is alphabetical (escalation < question)
        s.add(Escalation(q_id=q_id, summary=summary, status="open", reason=reason))
        s.commit()
        return q_id


def persist_answered(
    engine: Engine,
    asker_pid: str,
    question_text: str,
    text_fa: str,
    citations: list[Citation],
    now: datetime,
    trace: list | None = None,
    conversation_id: str | None = None,
    grounding: dict | None = None,
    llm_model: str | None = None,
    llm_latency_ms: int | None = None,
    prompt_version: str | None = None,
) -> str:
    from hr_assistant.platform.db.models import Answer as AnswerRow
    from hr_assistant.platform.db.models import Question

    with Session(engine) as s:
        q_id = new_question_id()
        s.add(
            Question(
                q_id=q_id,
                asker_pid=asker_pid,
                text=question_text,
                answer_status="answered",
                created_at=now,
                conversation_id=conversation_id,
                trace=trace,
                grounding=grounding,
                llm_model=llm_model,
                llm_latency_ms=llm_latency_ms,
                prompt_version=prompt_version,
            )
        )
        s.flush()  # explicit: default flush order is alphabetical (answer < question)
        s.add(
            AnswerRow(
                q_id=q_id,
                text_fa=text_fa,
                citations=[c.model_dump(mode="json") for c in citations],
                verified=True,
            )
        )
        s.commit()
        return q_id


def update_trace(engine: Engine, q_id: str, trace: list) -> None:
    """FR-GRAPH-06: write the COMPLETE node trace after the graph run.

    Nodes persist their rows before the tracing wrapper appends the final
    node's own entry, so run_answer_graph calls this once with the full trace.
    """
    from hr_assistant.platform.db.models import Question

    with Session(engine) as s:
        q = s.get(Question, q_id)
        if q is not None:
            q.trace = trace
            s.commit()


def person_status(engine: Engine, pid: str) -> str | None:
    from hr_assistant.platform.db.models import Person

    with Session(engine) as s:
        person = s.execute(select(Person).where(Person.pid == pid)).scalar_one_or_none()
        return person.status if person else None
