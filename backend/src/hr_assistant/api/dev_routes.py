"""Guarded dev/test routes (PLATFORM-STANDARDS §5.1, §6.2).

Exist only when ENV ∈ dev|test|demo (the app factory refuses to include them
otherwise → AT-ENV-01: every /dev/* route is 404 in pilot). Backing for the
Test Console; product code MUST NOT import this module.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from hr_assistant.core.settings import REPO_ROOT
from hr_assistant.platform.db.session import get_engine

router = APIRouter(prefix="/dev", tags=["dev"])

# Resolved from the repo root (the api container mounts both paths read-only).
GENERATED_DIR = REPO_ROOT / "data" / "synthetic" / "generated"
GOLDEN_PATH = REPO_ROOT / "eval" / "golden_f1.jsonl"
GENERATE_HINT = "uv run --project backend python -m data.synthetic.generate"

# Every table that holds run data. app_user goes too: it has an FK to person,
# so TRUNCATE ... CASCADE removes the demo accounts - which is why reset must
# re-run the FULL seed below, not only seed people.
_RESET_TABLES = (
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
)


def _require_generated_data() -> None:
    """Refuse BEFORE anything is written. /dev/reset truncates first, so a
    missing dataset must never leave an empty database behind - and a bare 500
    says nothing about what to run."""
    policies_dir = GENERATED_DIR / "policies"
    policies = sorted(policies_dir.glob("*-v1.docx")) if policies_dir.is_dir() else []
    if not (GENERATED_DIR / "people.json").is_file() or not policies:
        raise HTTPException(
            status_code=503,
            detail={
                "title": "synthetic data not generated",
                "detail": f"run: {GENERATE_HINT}",
            },
        )


def seed_demo_data() -> dict:
    """The demo dataset in one call (M7): demo people, demo accounts, golden
    set and - only while the knowledge base is EMPTY - the synthetic policy
    corpus at v1, ingested through the same path as HR uploads.

    Idempotent: an existing knowledge base is left untouched, so re-seeding
    after the "HR uploads v2" demo beat never resurrects the superseded v1.
    """
    _require_generated_data()
    from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider
    from hr_assistant.features.qa.adapters.golden_repo import seed_golden_items
    from hr_assistant.features.qa.adapters.ingest import ingest_version
    from hr_assistant.platform.db.models import Document
    from hr_assistant.platform.db.seed import seed
    from hr_assistant.platform.identity.local import seed_demo_users

    engine = get_engine()
    people = seed(engine)
    golden = seed_golden_items(engine, GOLDEN_PATH)
    demo_users = seed_demo_users(engine)
    # the new people's names must be known to the LLM privacy scan right away
    # (only when an adapter already exists - seeding never builds one)
    from hr_assistant.platform.llm.adapter import current_llm_adapter, register_identities

    adapter = current_llm_adapter()
    if adapter is not None:
        register_identities(adapter.registry, engine)

    policies = 0
    with Session(engine) as s:
        kb_empty = s.execute(select(func.count()).select_from(Document)).scalar_one() == 0
    if kb_empty:
        embedder = get_embedding_provider()
        for path in sorted((GENERATED_DIR / "policies").glob("*-v1.docx")):
            ingest_version(path, engine, embedder, mark_superseded=False)
            policies += 1

    return {
        "seeded_people": people,
        "golden_items": golden,
        "demo_users_created": demo_users,
        "policies_ingested": policies,
    }


@router.post("/seed")
def dev_seed() -> dict:
    return seed_demo_data()


@router.post("/reset")
def dev_reset() -> dict:
    """Truncate all run-data tables (synthetic/dev only) then re-seed the
    WHOLE demo dataset - including the demo accounts that the cascade removes.

    Refuses (503) before truncating when the generated dataset is missing.
    Schema rebuilds go through Alembic, not this route.
    """
    from sqlalchemy import text

    _require_generated_data()
    engine = get_engine()
    with engine.begin() as conn:
        for table in _RESET_TABLES:
            conn.execute(text(f'TRUNCATE TABLE "{table}" CASCADE'))
    return {"reset": True, **seed_demo_data()}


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
