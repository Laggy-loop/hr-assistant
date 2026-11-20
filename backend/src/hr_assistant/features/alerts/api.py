"""Alerts feature API — recompute + feedback (FR-11/AT-F2-07).

Mounted under /api/v1/alerts by the app factory. RBAC filtering of alert
views arrives in M5; recompute is a service operation (HR/dev in the RBAC
matrix — enforcement lands with M5 auth).
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hr_assistant.features.alerts.service import RecomputeResult, recompute_alerts
from hr_assistant.platform.db.session import get_engine
from hr_assistant.platform.llm.adapter import get_llm_adapter

router = APIRouter(tags=["alerts"])


class RecomputeResponse(BaseModel):
    created_alerts: int
    alerts: list[dict]


@router.post("/recompute", response_model=RecomputeResponse)
def recompute(
    engine: Engine = Depends(get_engine),
    adapter: Any = Depends(get_llm_adapter),
) -> RecomputeResponse:
    result: RecomputeResult = recompute_alerts(engine=engine, adapter=adapter)
    return RecomputeResponse(created_alerts=result["created_alerts"], alerts=result["alerts"])


class FeedbackRequest(BaseModel):
    label: Literal["useful", "not_relevant"]
    by_pid: str = Field(min_length=2, max_length=64)


@router.post("/{alert_id}/feedback")
def feedback(alert_id: str, body: FeedbackRequest, engine: Engine = Depends(get_engine)) -> dict:
    """Manager/HR feedback on an alert (FR-11) — persisted and visible to HR
    (AT-F2-07). RBAC on who may give it lands with M5."""
    from datetime import UTC, datetime

    from sqlalchemy.exc import IntegrityError

    from hr_assistant.platform.db.models import Alert, AlertFeedback

    with Session_local(engine) as s:
        if s.get(Alert, alert_id) is None:
            raise HTTPException(status_code=404, detail={"title": "alert not found"})
        row = AlertFeedback(alert_id=alert_id, by_pid=body.by_pid, label=body.label)
        s.add(row)
        try:
            s.commit()
        except IntegrityError as exc:
            raise HTTPException(status_code=404, detail={"title": "alert not found"}) from exc
        return {
            "alert_id": alert_id,
            "label": body.label,
            "by_pid": body.by_pid,
            "recorded": True,
            "at": datetime.now(UTC).isoformat(),
        }


def Session_local(engine: Engine) -> Session:
    from sqlalchemy.orm import Session

    return Session(engine)
