""" "Me" routes (FR-15): transparency notice + the caller's data categories.

Hybrid transparency model (PRD §5 F2 / BUILD-SPEC §2): employees see the notice
(versioned, ack stored) and which data categories the tool uses about them —
NEVER alert content (AT-NOTICE-02).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hr_assistant.core.i18n.fa import MESSAGES_FA
from hr_assistant.core.settings import load_tunable
from hr_assistant.platform.audit import audit
from hr_assistant.platform.auth import AuthUser, get_auth_user
from hr_assistant.platform.db.models import NoticeAck
from hr_assistant.platform.db.session import get_engine

router = APIRouter(prefix="/me", tags=["me"])

NOTICE_VERSION = "1.0.0"


def _notice_payload() -> dict:
    cfg = load_tunable("app.yaml").get("transparency", {})
    return {
        "version": NOTICE_VERSION,
        "title_fa": MESSAGES_FA["notice_title_fa"],
        "body_fa": MESSAGES_FA["notice_body_fa"],
        "data_categories_fa": cfg.get("data_categories_fa", []),
        "no_automated_decisions_fa": MESSAGES_FA["notice_no_automated_fa"],
    }


def _has_acknowledged(engine: Engine, pid: str) -> bool:
    with Session(engine) as s:
        row = s.execute(
            select(NoticeAck).where(
                NoticeAck.pid == pid, NoticeAck.notice_version == NOTICE_VERSION
            )
        ).scalar_one_or_none()
        return row is not None


@router.get("/notice")
def get_notice(
    engine: Engine = Depends(get_engine), user: AuthUser = Depends(get_auth_user)
) -> dict:
    return {**_notice_payload(), "acknowledged": _has_acknowledged(engine, user.pid)}


@router.post("/notice/ack")
def ack_notice(
    engine: Engine = Depends(get_engine), user: AuthUser = Depends(get_auth_user)
) -> dict:
    with Session(engine) as s:
        if not _has_acknowledged(engine, user.pid):
            s.add(NoticeAck(pid=user.pid, notice_version=NOTICE_VERSION))
            audit(
                s,
                actor_pid=user.pid,
                action="notice.ack",
                object_type="notice",
                object_id=NOTICE_VERSION,
            )
            s.commit()
    return {"acknowledged": True, "version": NOTICE_VERSION}


@router.get("/data-categories")
def data_categories(user: AuthUser = Depends(get_auth_user)) -> dict:
    """Categories used about the CALLER — never alert content (AT-NOTICE-02)."""
    cfg = load_tunable("app.yaml").get("transparency", {})
    return {
        "pid": user.pid,
        "categories_fa": cfg.get("data_categories_fa", []),
        "note_fa": MESSAGES_FA["data_categories_note_fa"],
        # deliberately NO alert fields here (AT-NOTICE-02)
    }
