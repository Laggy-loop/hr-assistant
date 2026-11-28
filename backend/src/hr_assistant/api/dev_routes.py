"""Guarded dev/test routes (PLATFORM-STANDARDS §5.1, §6.2).

Exist only when ENV ∈ dev|test|demo (the app factory refuses to include them
otherwise → AT-ENV-01: every /dev/* route is 404 in pilot). Backing for the
Test Console; product code MUST NOT import this module.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from hr_assistant.platform.db.session import get_engine

router = APIRouter(prefix="/dev", tags=["dev"])


@router.post("/seed")
def dev_seed() -> dict:
    from hr_assistant.features.qa.adapters.golden_repo import seed_golden_items
    from hr_assistant.platform.db.seed import seed
    from hr_assistant.platform.identity.local import seed_demo_users

    n = seed()
    engine = get_engine()
    golden = seed_golden_items(engine, Path(__file__).parents[3] / "eval" / "golden_f1.jsonl")
    demo_users = seed_demo_users(engine)
    return {"seeded_people": n, "golden_items": golden, "demo_users_created": demo_users}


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
def dev_impersonate(role: str) -> dict:
    """Console role switcher (§6.2 screen 7): demo JWT for a role, no password."""
    from hr_assistant.platform.auth import ROLES, create_token, demo_login
    from hr_assistant.platform.db.session import get_engine

    if role not in ROLES:
        raise HTTPException(status_code=422, detail={"title": f"role must be one of {ROLES}"})
    user = demo_login(role, get_engine())  # type: ignore[arg-type]
    return {"token": create_token(user), "pid": user.pid, "role": user.role}


@router.get("/audit")
def dev_audit(limit: int = 50) -> dict:
    """Console audit viewer (§6.2 screen 8)."""
    from sqlalchemy import select

    from hr_assistant.platform.db.models import AuditLog
    from hr_assistant.platform.db.session import get_engine

    with Session(get_engine()) as s:
        rows = s.execute(select(AuditLog).order_by(AuditLog.at.desc()).limit(limit)).scalars().all()
        return {
            "rows": [
                {
                    "id": r.id,
                    "actor_pid": r.actor_pid,
                    "action": r.action,
                    "object_type": r.object_type,
                    "object_id": r.object_id,
                    "at": r.at.isoformat() if r.at else None,
                }
                for r in rows
            ]
        }


@router.get("/llm-payloads")
def dev_llm_payloads() -> dict:
    from hr_assistant.platform.llm.recorder import get_recorded_payloads

    return {"payloads": get_recorded_payloads()}


@router.get("/retrieval-trace/{q_id}")
def dev_retrieval_trace(q_id: str) -> dict:
    """F1 inspector (§6.2 screen 3): q_id carries the question TEXT (dev tool) —
    returns retrieved chunks, verifier verdict, and the generated answer."""
    from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider
    from hr_assistant.features.qa.adapters.retrieve import retrieve
    from hr_assistant.features.qa.service import generate_from_llm
    from hr_assistant.platform.db.session import get_engine
    from hr_assistant.platform.llm.adapter import LLMAdapter

    engine = get_engine()
    chunks = retrieve(q_id, engine, get_embedding_provider())
    if not chunks:
        return {"chunks": [], "verdict": "no-chunks", "answer": None}
    try:
        llm_out = generate_from_llm(q_id, chunks, LLMAdapter())
        verdict = llm_out.get("status", "unknown")
        answer = llm_out.get("text_fa", "")
        cited = llm_out.get("cited_chunk_ids", [])
    except Exception as exc:  # noqa: BLE001 — inspector must not crash
        verdict, answer, cited = f"llm-error: {exc}", "", []
    return {
        "chunks": [
            c.citation_dict() | {"score": round(c.rrf_score, 4), "text": c.text[:200]}
            for c in chunks
        ],
        "verdict": verdict,
        "cited_chunk_ids": cited,
        "answer": answer,
    }


@router.post("/eval/run")
def dev_eval_run() -> dict:
    """Eval runner (§6.2 screen 6): golden-set retrieval metrics (phase v2)."""
    from hr_assistant.api.eval_runner import run_retrieval_eval

    return run_retrieval_eval()
