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


def persist_unknown(engine: Engine, asker_pid: str, question_text: str, now: datetime) -> str:
    """FR-04: question row (unknown) + escalation with a conversation summary.

    Escalation shares the question's q_id (BUILD-SPEC §3: one per question);
    the returned value is what Answer.escalation_id carries.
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
            )
        )
        s.flush()  # explicit: default flush order is alphabetical (escalation < question)
        s.add(Escalation(q_id=q_id, summary=summary, status="open"))
        s.commit()
        return q_id


def persist_answered(
    engine: Engine,
    asker_pid: str,
    question_text: str,
    text_fa: str,
    citations: list[Citation],
    now: datetime,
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


def person_status(engine: Engine, pid: str) -> str | None:
    from hr_assistant.platform.db.models import Person

    with Session(engine) as s:
        person = s.execute(select(Person).where(Person.pid == pid)).scalar_one_or_none()
        return person.status if person else None
