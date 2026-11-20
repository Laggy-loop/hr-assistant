"""Guarded dev/test routes (PLATFORM-STANDARDS §5.1, §6.2).

Exist only when ENV ∈ dev|test|demo (the app factory refuses to include them
otherwise → AT-ENV-01: every /dev/* route is 404 in pilot). Backing for the
Test Console; product code MUST NOT import this module.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/dev", tags=["dev"])


@router.post("/seed")
def dev_seed() -> dict:
    from hr_assistant.platform.db.seed import seed

    n = seed()
    return {"seeded_people": n}


@router.post("/reset")
def dev_reset() -> dict:
    """Truncate all app tables (synthetic/dev only) then re-seed people.

    Schema rebuilds go through Alembic, not this route.
    """
    from sqlalchemy import text

    from hr_assistant.platform.db.seed import seed
    from hr_assistant.platform.db.session import get_engine

    engine = get_engine()
    tables = [
        "alert_feedback",
        "alert",
        "escalation",
        "answer",
        "question",
        "checkin",
        "notice_ack",
        "audit_log",
        "signal_event",
        "baseline",
        "chunk",
        "document",
        "person_identity",
        "person",
        "team",
    ]
    with engine.begin() as conn:
        for t in tables:
            conn.execute(text(f'TRUNCATE TABLE "{t}" CASCADE'))
    n = seed(engine)
    return {"reset": True, "seeded_people": n}


@router.post("/clock/advance")
def dev_clock_advance(days: int = 0, weeks: int = 0) -> dict:
    from hr_assistant.core.clock import get_clock

    clock = get_clock()
    advance = getattr(clock, "advance", None)
    if advance is None:
        raise HTTPException(status_code=409, detail="active clock is not advanceable")
    advance(days=days, weeks=weeks)
    return {"now": clock.now().isoformat()}


@router.post("/impersonate")
def dev_impersonate(pid: str) -> dict:
    # RBAC impersonation arrives with M5 (needs the auth dependency); listed in
    # PLATFORM-STANDARDS §6.2 and implemented there.
    raise HTTPException(status_code=501, detail="impersonation arrives with M5 (RBAC)")


@router.get("/llm-payloads")
def dev_llm_payloads() -> dict:
    from hr_assistant.platform.llm.recorder import get_recorded_payloads

    return {"payloads": get_recorded_payloads()}


@router.get("/retrieval-trace/{q_id}")
def dev_retrieval_trace(q_id: str) -> dict:
    raise HTTPException(
        status_code=501, detail="retrieval trace arrives with the F1 inspector (M5)"
    )


@router.post("/eval/run")
def dev_eval_run() -> dict:
    raise HTTPException(status_code=501, detail="eval runner arrives with the Test Console (M5)")
