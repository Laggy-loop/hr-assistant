"""Alerts feature API (BUILD-SPEC §2 RBAC matrix, FR-11/13/14).

Routes (mounted under /api/v1/alerts):
  GET    /                       list — manager: own team; hr/ceo: all; employee: 403
  GET    /{alert_id}             detail — same visibility + AUDIT row (FR-14)
  POST   /{alert_id}/feedback    manager (own team) | hr — ceo TBD (Q7) → 403
  POST   /{alert_id}/approve     hr only — tier C pending_hr → visible
  POST   /minutes                hr — minutes docx ingestion (FR-12)
  POST   /recompute              hr — F2 pipeline run

Every alert READ and every feedback/approve writes an audit row (FR-14).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hr_assistant.core.errors import ForbiddenError
from hr_assistant.core.settings import REPO_ROOT
from hr_assistant.features.alerts.service import RecomputeResult, recompute_alerts
from hr_assistant.platform.audit import audit as write_audit
from hr_assistant.platform.auth import AuthUser, get_auth_user, manager_team_pids
from hr_assistant.platform.db.models import Alert, AlertFeedback, PersonIdentity
from hr_assistant.platform.db.models import SignalEvent as SignalEventRow
from hr_assistant.platform.db.session import get_engine
from hr_assistant.platform.llm.adapter import get_llm_adapter

router = APIRouter(tags=["alerts"])


def _display_names(s: Session, rows: list[Alert], user: AuthUser) -> dict[str, str]:
    """Who each alert is about, for the roles that may see alert DETAILS
    (BUILD-SPEC §2: manager own team, HR all). The CEO sees every alert but
    the granularity of CEO alert details is an open decision (QUESTIONS.md
    Q7), so names are withheld there until it is decided."""
    if user.role == "ceo":
        return {}
    identities = s.execute(
        select(PersonIdentity.pid, PersonIdentity.display_name).where(
            PersonIdentity.pid.in_([r.pid for r in rows])
        )
    ).all()
    return {pid: name for pid, name in identities}


def _visible_alerts(s: Session, user: AuthUser, engine: Engine) -> list[Alert]:
    """RBAC-filtered alerts (AT-RBAC-01..03)."""
    if user.role == "employee":
        raise ForbiddenError("employees never see alerts — including their own")
    rows = list(s.execute(select(Alert).order_by(Alert.created_at.desc())).scalars().all())
    if user.role == "manager":
        team = manager_team_pids(engine, user.pid)
        rows = [r for r in rows if r.pid in team]
    return rows


def _can_see(s: Session, user: AuthUser, engine: Engine, alert: Alert) -> bool:
    if user.role in ("hr", "ceo"):
        return True
    if user.role == "manager":
        return alert.pid in manager_team_pids(engine, user.pid)
    return False  # employee


@router.get("")
def list_alerts(
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    with Session(engine) as s:
        rows = _visible_alerts(s, user, engine)
        names = _display_names(s, rows, user)
        payload = [
            {
                "alert_id": r.alert_id,
                "pid": r.pid,
                "display_name": names.get(r.pid),
                "tier": r.tier,
                "status": r.status,
                "signals": [e["signal"] for e in r.evidence],
                "explanation_fa": r.explanation_fa,
                "suggested_response_fa": r.suggested_response_fa,
                "evidence": r.evidence,
            }
            for r in rows
        ]
        write_audit(
            s,
            actor_pid=user.pid,
            action="alert.list",
            object_type="alert",
            object_id=f"count={len(rows)}",
        )
        s.commit()
    return {"alerts": payload, "count": len(payload)}


@router.get("/{alert_id}")
def get_alert(
    alert_id: str,
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    with Session(engine) as s:
        alert = s.get(Alert, alert_id)
        if alert is None:
            raise HTTPException(status_code=404, detail={"title": "alert not found"})
        if not _can_see(s, user, engine, alert):
            raise ForbiddenError("you may not see this alert")
        feedback = (
            s.execute(select(AlertFeedback).where(AlertFeedback.alert_id == alert_id))
            .scalars()
            .all()
        )
        names = _display_names(s, [alert], user)
        write_audit(
            s, actor_pid=user.pid, action="alert.read", object_type="alert", object_id=alert_id
        )
        s.commit()
        return {
            "alert_id": alert.alert_id,
            "pid": alert.pid,
            "display_name": names.get(alert.pid),
            "tier": alert.tier,
            "status": alert.status,
            "evidence": alert.evidence,
            "explanation_fa": alert.explanation_fa,
            "suggested_response_fa": alert.suggested_response_fa,
            "feedback": [{"by_pid": f.by_pid, "label": f.label} for f in feedback],
        }


class FeedbackRequest(BaseModel):
    label: Literal["useful", "not_relevant"]


@router.post("/{alert_id}/feedback")
def feedback(
    alert_id: str,
    body: FeedbackRequest,
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    """Manager (own team) and HR give feedback (FR-11/AT-F2-07). Employee: 403.
    CEO feedback is TBD (QUESTIONS.md Q7) → 403 until decided."""
    if user.role not in ("manager", "hr"):
        raise ForbiddenError("feedback is manager/HR only (CEO access is TBD, Q7)")
    with Session(engine) as s:
        alert = s.get(Alert, alert_id)
        if alert is None:
            raise HTTPException(status_code=404, detail={"title": "alert not found"})
        if user.role == "manager" and not _can_see(s, user, engine, alert):
            raise ForbiddenError("you may only give feedback on your own team's alerts")
        s.add(AlertFeedback(alert_id=alert_id, by_pid=user.pid, label=body.label))
        write_audit(
            s, actor_pid=user.pid, action="alert.feedback", object_type="alert", object_id=alert_id
        )
        s.commit()
    return {"alert_id": alert_id, "label": body.label, "by_pid": user.pid, "recorded": True}


@router.post("/{alert_id}/approve")
def approve(
    alert_id: str,
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    """HR approves a tier-C alert → visible to the manager (FR-10/AT-F2-06)."""
    if user.role != "hr":
        raise ForbiddenError("tier-C approval is HR-only")
    with Session(engine) as s:
        alert = s.get(Alert, alert_id)
        if alert is None:
            raise HTTPException(status_code=404, detail={"title": "alert not found"})
        if alert.tier != "C" or alert.status != "pending_hr":
            raise HTTPException(
                status_code=409,
                detail={
                    "title": "not approvable",
                    "detail": f"tier={alert.tier} status={alert.status}",
                },
            )
        alert.status = "visible"
        write_audit(
            s, actor_pid=user.pid, action="alert.approve", object_type="alert", object_id=alert_id
        )
        s.commit()
        return {"alert_id": alert_id, "status": alert.status}


class RecomputeResponse(BaseModel):
    created_alerts: int
    alerts: list[dict]


@router.post("/recompute", response_model=RecomputeResponse)
def recompute(
    engine: Engine = Depends(get_engine),
    adapter: Any = Depends(get_llm_adapter),
    user: AuthUser = Depends(get_auth_user),
) -> RecomputeResponse:
    """HR/dev operation (§8 /signals/recompute) — RBAC: hr."""
    if user.role != "hr":
        raise ForbiddenError("recompute is HR-only")
    result: RecomputeResult = recompute_alerts(engine=engine, adapter=adapter)
    return RecomputeResponse(created_alerts=result["created_alerts"], alerts=result["alerts"])


@router.post("/minutes")
async def upload_minutes(
    file: UploadFile,
    engine: Engine = Depends(get_engine),
    adapter: Any = Depends(get_llm_adapter),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    """HR uploads a minutes docx (FR-12) → parsed contribution events persisted."""
    if user.role != "hr":
        raise ForbiddenError("minutes upload is HR-only")
    if not file.filename or not file.filename.endswith(".docx"):
        raise HTTPException(status_code=415, detail={"title": "minutes must be a .docx file"})
    import tempfile

    from hr_assistant.features.alerts.adapters.minutes_ingest import ingest_minutes_corpus

    tmp_dir = Path(tempfile.mkdtemp())
    # Standard name so the corpus glob picks up exactly this upload.
    tmp = tmp_dir / "meeting-upload.docx"
    tmp.write_bytes(await file.read())
    import os

    # Resolved from the repo root, never the working directory (the api
    # container's CWD is /app/backend; the data is mounted under /app/data).
    people_path = Path(
        os.environ.get(
            "MINUTES_ROSTER_PATH", REPO_ROOT / "data" / "synthetic" / "generated" / "people.json"
        )
    )
    if not people_path.exists():
        raise HTTPException(status_code=503, detail={"title": "generate synthetic data first"})
    people = json.loads(people_path.read_text(encoding="utf-8"))
    try:
        events = ingest_minutes_corpus(tmp_dir, engine, adapter, people)
    except ValueError as exc:
        # AT-F2-08: reject with a clear error, no guessing
        raise HTTPException(
            status_code=422, detail={"title": "unparseable minutes", "detail": str(exc)}
        ) from exc
    _persist_minutes_events(engine, events)
    with Session(engine) as s:
        write_audit(
            s,
            actor_pid=user.pid,
            action="minutes.upload",
            object_type="minutes",
            object_id=file.filename or "minutes.docx",
        )
        s.commit()
    return {"events_persisted": len(events), "file": file.filename}


def _persist_minutes_events(engine: Engine, events: list) -> None:
    with Session(engine) as s:
        existing = {
            (row.pid, row.type, row.occurred_at)
            for row in s.execute(select(SignalEventRow)).scalars().all()
        }
        for event in events:
            if (event.pid, event.signal, event.occurred_at) in existing:
                continue
            s.add(
                SignalEventRow(
                    pid=event.pid,
                    type=event.signal,
                    source=event.source,
                    occurred_at=event.occurred_at,
                    value=event.value,
                )
            )
        s.commit()
