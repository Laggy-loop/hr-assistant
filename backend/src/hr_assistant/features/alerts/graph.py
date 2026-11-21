"""Alerts graphs (M6, BUILD-SPEC §7 graphs 2-3).

alert_graph: compute (recompute_alerts) → human_review (LangGraph interrupt
when tier-C alerts await approval) → apply decision → END. The checkpointer
makes the interrupted run survive restarts and resume exactly at the review
node (skill rule 4; BUILD-SPEC §7 human-in-the-loop).

checkin_graph: the assistant asks the manager a short weekly question →
interrupt until the manager answers (possibly hours later) → persist the
observation (FR-09).

Dependencies are injected closures; state is explicit; every write is gated
by the human-review node or an explicit resume payload.
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.engine import Engine

from hr_assistant.features.alerts.service import persist_checkin, recompute_alerts


class AlertGraphState(TypedDict, total=False):
    created_alerts: int
    pending: list[dict[str, Any]]
    approved: list[dict[str, Any]]


def build_alert_graph(engine: Engine, adapter: Any, checkpointer: Any | None = None) -> Any:
    def compute_node(_: AlertGraphState) -> dict[str, Any]:
        result = recompute_alerts(engine=engine, adapter=adapter)
        pending = []
        from sqlalchemy import select
        from sqlalchemy.orm import Session

        from hr_assistant.platform.db.models import Alert

        with Session(engine) as s:
            for alert in (
                s.execute(select(Alert).where(Alert.status == "pending_hr")).scalars().all()
            ):
                pending.append({"alert_id": alert.alert_id, "pid": alert.pid, "tier": alert.tier})
        return {"created_alerts": result["created_alerts"], "pending": pending}

    def review_node(state: AlertGraphState) -> dict[str, Any]:
        from datetime import UTC, datetime

        from langgraph.types import interrupt
        from sqlalchemy.orm import Session

        from hr_assistant.platform.audit import audit as write_audit
        from hr_assistant.platform.db.models import Alert

        pending = state.get("pending", [])
        if not pending:
            return {"approved": []}

        decision = interrupt(
            {
                "pending_alerts": pending,
                "proposal_fa": "تأیید نمایش هشدارهای سطح C به مدیر مستقیم (پس از برنامه‌های روتین HR)",
            }
        )
        approved: list[dict[str, Any]] = []
        with Session(engine) as s:
            for alert_id in decision.get("approve", []):
                alert = s.get(Alert, alert_id)
                if alert is None or alert.tier != "C" or alert.status != "pending_hr":
                    continue  # resume payload may be stale; skip, never guess
                alert.status = "visible"
                write_audit(
                    s,
                    actor_pid=decision.get("by_pid"),
                    action="alert.approve",
                    object_type="alert",
                    object_id=alert_id,
                )
                approved.append({"alert_id": alert_id, "status": "visible"})
            s.commit()
        return {"approved": approved, "decided_at": datetime.now(UTC).isoformat()}

    builder = StateGraph(AlertGraphState)
    # nodes are plain sync callables over the injected deps; add_node typing is
    # over-permissive in this langgraph version -> ignore the overload noise
    builder.add_node("compute", compute_node)  # type: ignore[call-overload]
    builder.add_node("human_review", review_node)
    builder.add_edge(START, "compute")
    builder.add_edge("compute", "human_review")
    builder.add_edge("human_review", END)
    return builder.compile(checkpointer=checkpointer)


class CheckinGraphState(TypedDict, total=False):
    manager_pid: str
    pid: str
    week: str
    person_name: str
    question_fa: str
    response: dict[str, Any]


def build_checkin_graph(
    engine: Engine, clock: Any | None = None, checkpointer: Any | None = None
) -> Any:
    def ask_node(state: CheckinGraphState) -> dict[str, Any]:
        from hr_assistant.core.i18n.fa import MESSAGES_FA

        question = MESSAGES_FA["checkin_question_fa"].format(name=state.get("person_name", "همکار"))
        return {"question_fa": question}

    def wait_response_node(state: CheckinGraphState) -> dict[str, Any]:
        from datetime import UTC, datetime

        from langgraph.types import interrupt

        response = interrupt({"question_fa": state["question_fa"], "week": state["week"]})
        now = datetime.now(UTC)
        persist_checkin(
            engine=engine,
            manager_pid=state["manager_pid"],
            pid=state["pid"],
            week=state["week"],
            observation=response.get("observation", "neutral"),
            note=response.get("note"),
            now=now,
        )
        return {"response": response}

    builder = StateGraph(CheckinGraphState)
    builder.add_node("ask", ask_node)
    builder.add_node("wait_response", wait_response_node)
    builder.add_edge(START, "ask")
    builder.add_edge("ask", "wait_response")
    builder.add_edge("wait_response", END)
    return builder.compile(checkpointer=checkpointer)
