"""QA feature API router (thin: parse → call service → map errors).

Mounted by the app factory under /api/v1 (final paths: /api/v1/qa/chat,
/api/v1/qa/questions/unanswered, /api/v1/qa/documents).
Dependencies come from platform helpers (features → platform → core layering).
Business logic lives in service.py — never here (PLATFORM-STANDARDS §4).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hr_assistant.core.errors import AppError, ForbiddenError
from hr_assistant.features.qa.graph import run_answer_graph
from hr_assistant.features.qa.schemas import Answer, ChatRequest, ChatResponse
from hr_assistant.platform.audit import audit as write_audit
from hr_assistant.platform.auth import AuthUser, get_auth_user
from hr_assistant.platform.db.models import Escalation, Question
from hr_assistant.platform.db.session import get_engine
from hr_assistant.platform.llm.adapter import get_llm_adapter

if TYPE_CHECKING:
    from hr_assistant.platform.llm.adapter import LLMAdapter

router = APIRouter(tags=["qa"])  # prefix /api/v1/qa is added by the app factory

# DEMO_DEFAULT asker: the synthetic introvert employee (works because the
# generator uses the same dev-default PID_SECRET as the server).


def _demo_asker_pid() -> str:
    from hr_assistant.core.ids import pseudonymize

    return pseudonymize("intro")


@router.post("/chat", response_model=ChatResponse)
def chat(
    req: ChatRequest,
    engine: Engine = Depends(get_engine),
    adapter: LLMAdapter = Depends(get_llm_adapter),
) -> ChatResponse:
    """F1 over the fixed §3 answer graph (FR-GRAPH-01). LLM* errors are
    re-raised by run_answer_graph and mapped to problem responses here (D3/D5)."""
    asker = req.asker_pid or _demo_asker_pid()
    try:
        from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider

        result = run_answer_graph(
            question=req.question,
            asker_pid=asker,
            engine=engine,
            adapter=adapter,
            embedder=get_embedding_provider(),
            conversation_id=req.conversation_id,
        )
    except AppError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.to_problem()) from exc
    return ChatResponse(
        answer=Answer(**result["answer"]),
        q_id=result.get("q_id"),
        conversation_id=result.get("conversation_id"),
    )


@router.get("/questions/unanswered")
def unanswered_questions(
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    """HR-only list of unanswered questions with escalation summaries (FR-04)."""
    if user.role != "hr":
        raise ForbiddenError("unanswered questions are HR-only")
    with Session(engine) as s:
        rows = s.execute(
            select(Question, Escalation)
            .outerjoin(Escalation, Escalation.q_id == Question.q_id)
            .where(Question.answer_status == "unknown")
            .order_by(Question.created_at.desc())
        ).all()
        return {
            "questions": [
                {
                    "q_id": q.q_id,
                    "question": q.text,
                    "asked_at": q.created_at.isoformat() if q.created_at else None,
                    "escalation_status": e.status if e else None,
                    "summary_fa": e.summary if e else None,
                }
                for q, e in rows
            ]
        }


@router.post("/documents")
async def upload_document(
    file: UploadFile,
    category: str = "company_policy",  # company_policy | labor_ministry (v0.2.0)
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    """HR uploads a policy or ministry docx version (FR-03): parse -> ingest -> supersede.

    `category` selects the knowledge-base bucket the citation will name:
    company_policy (default) or labor_ministry (قوانین وزارت کار)."""
    if user.role != "hr":
        raise ForbiddenError("document upload is HR-only")
    if category not in ("company_policy", "labor_ministry"):
        raise HTTPException(
            status_code=422,
            detail={
                "title": "invalid category",
                "detail": "category must be company_policy or labor_ministry",
            },
        )
    if not file.filename or not file.filename.endswith(".docx"):
        raise HTTPException(status_code=415, detail={"title": "policy must be a .docx file"})
    import tempfile

    from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider
    from hr_assistant.features.qa.adapters.ingest import ingest_version

    tmp_dir = Path(tempfile.mkdtemp())
    tmp = tmp_dir / (file.filename or "policy.docx")
    tmp.write_bytes(await file.read())
    try:
        parsed = ingest_version(
            tmp, engine, get_embedding_provider(), mark_superseded=True, category=category
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail={"title": "unparseable policy", "detail": str(exc)}
        ) from exc
    with Session(engine) as s:
        write_audit(
            s,
            actor_pid=user.pid,
            action="document.upload",
            object_type="document",
            object_id=f"{parsed.doc_id}@{parsed.version}",
        )
        s.commit()
    return {
        "doc_id": parsed.doc_id,
        "version": parsed.version,
        "clauses": len(parsed.clauses),
        "effective_date": parsed.effective_date.isoformat(),
    }
