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


@router.post("/chat", response_model=ChatResponse)
def chat(
    req: ChatRequest,
    engine: Engine = Depends(get_engine),
    adapter: LLMAdapter = Depends(get_llm_adapter),
    user: AuthUser = Depends(get_auth_user),
) -> ChatResponse:
    """F1 over the fixed §3 answer graph (FR-GRAPH-01). The asker is ALWAYS the
    token's pid (FR-AUTH-06, fixes D6 — no body override). LLM* errors are
    re-raised by run_answer_graph and mapped to problem responses here (D3/D5)."""
    try:
        from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider

        result = run_answer_graph(
            question=req.question,
            asker_pid=user.pid,
            engine=engine,
            adapter=adapter,
            embedder=get_embedding_provider(),
            conversation_id=req.conversation_id,
            asker_role=user.role,
        )
    except AppError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.to_problem()) from exc
    from hr_assistant.features.qa.schemas import ChatMeta

    return ChatResponse(
        answer=Answer(**result["answer"]),
        q_id=result.get("q_id"),
        conversation_id=result.get("conversation_id"),
        meta=ChatMeta(
            llm=result.get("llm"),
            reason=result.get("reason"),
            trace_id=result.get("q_id"),
        ),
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


@router.get("/documents")
def list_documents(
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    """Knowledge-base inventory (v0.2.3, admin console): HR | CEO only."""
    if user.role not in ("hr", "ceo"):
        raise ForbiddenError("knowledge base is HR/CEO-only")
    from sqlalchemy import select

    from hr_assistant.platform.db.models import Document

    with Session(engine) as s:
        rows = (
            s.execute(select(Document).order_by(Document.doc_id, Document.version)).scalars().all()
        )
        return {
            "documents": [
                {
                    "doc_id": d.doc_id,
                    "version": d.version,
                    "title": d.title,
                    "category": d.category,
                    "status": d.status,
                    "effective_date": d.effective_date.isoformat(),
                    "uploaded_by": d.uploaded_by,
                }
                for d in rows
            ]
        }


@router.post("/documents/preview")
async def preview_document(
    file: UploadFile,
    category: str = "company_policy",
    doc_id: str | None = None,
    version: str | None = None,
    title: str | None = None,
    effective_date: str | None = None,
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    """Review-before-register (v0.2.3): parse .docx/.pdf, store a DRAFT, return
    the extracted text for review. Nothing enters the knowledge base until
    POST /documents/confirm — HR | CEO only."""
    if user.role not in ("hr", "ceo"):
        raise ForbiddenError("knowledge base is HR/CEO-only")
    if category not in ("company_policy", "labor_ministry"):
        raise HTTPException(
            status_code=422,
            detail={"title": "دسته سند باید company_policy یا labor_ministry باشد"},
        )
    name = file.filename or ""
    lower = name.lower()
    if not (lower.endswith(".docx") or lower.endswith(".pdf")):
        raise HTTPException(
            status_code=415, detail={"title": "فقط فایل .docx یا .pdf پذیرفته می‌شود"}
        )
    import hashlib
    import tempfile
    from datetime import date as _date

    from hr_assistant.features.qa.adapters.docx_parse import parse_policy_docx
    from hr_assistant.features.qa.adapters.draft_store import Draft, save_draft
    from hr_assistant.features.qa.adapters.pdf_parse import default_version_for, parse_pdf

    tmp_dir = Path(tempfile.mkdtemp())
    tmp = tmp_dir / (name or "upload.docx")
    tmp.write_bytes(await file.read())
    sha = hashlib.sha256(tmp.read_bytes()).hexdigest()

    try:
        if lower.endswith(".pdf"):
            resolved_id, clauses = parse_pdf(tmp, doc_id=doc_id)
            doc_title = title or tmp.stem
            ver = version or default_version_for(tmp)
        else:
            parsed = parse_policy_docx(tmp)
            resolved_id = doc_id or parsed.doc_id
            clauses = parsed.clauses
            doc_title = title or parsed.title
            ver = version or parsed.version
        eff = (
            _date.fromisoformat(effective_date)
            if effective_date
            else parsed.effective_date
            if lower.endswith(".docx")
            else _date.today()
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail={"title": "فایل قابل استخراج نبود", "detail": str(exc)}
        ) from exc
    except Exception as exc:  # noqa: BLE001 - broken/encrypted PDF etc.
        raise HTTPException(
            status_code=422,
            detail={"title": "فایل قابل استخراج نبود", "detail": str(exc)[:200]},
        ) from exc

    if not clauses:
        raise HTTPException(
            status_code=422,
            detail={"title": "متنی استخراج نشد — فایل اسکن‌شده/خالی است و OCR در آلفا نداریم"},
        )
    draft = Draft(
        filename=name,
        doc_id=resolved_id,
        version=ver,
        title=doc_title,
        category=category,
        effective_date=eff,
        clauses=list(clauses),
        source_sha256=sha,
    )
    draft_id = save_draft(draft)
    return {
        "draft_id": draft_id,
        "doc_id": resolved_id,
        "version": ver,
        "title": doc_title,
        "category": category,
        "effective_date": eff.isoformat(),
        "clause_count": len(clauses),
        "text_preview": draft.text_preview(),
    }


@router.post("/documents/confirm")
def confirm_document(
    body: dict,
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    """Commit a REVIEWED draft into the knowledge base (v0.2.3, HR | CEO only)."""
    if user.role not in ("hr", "ceo"):
        raise ForbiddenError("knowledge base is HR/CEO-only")
    draft_id = str(body.get("draft_id", ""))
    from hr_assistant.features.qa.adapters.draft_store import pop_draft
    from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider
    from hr_assistant.features.qa.adapters.ingest import ingest_parsed

    draft = pop_draft(draft_id)
    if draft is None:
        raise HTTPException(
            status_code=404,
            detail={"title": "پیش‌نویس یافت نشد — احتمالاً منقضی شده؛ دوباره آپلود کنید"},
        )
    try:
        ingest_parsed(
            engine,
            doc_id=draft.doc_id,
            title=draft.title,
            version=draft.version,
            effective_date=draft.effective_date,
            category=draft.category,
            clauses=draft.clauses,
            embedder=get_embedding_provider(),
            mark_superseded=True,
            source_sha256=draft.source_sha256,
            uploaded_by=user.pid,
        )
    except ValueError as exc:
        duplicate = str(exc).startswith("duplicate content")
        raise HTTPException(
            status_code=409 if duplicate else 422,
            detail={
                "title": "محتوای تکراری است" if duplicate else "ثبت ناموفق",
                "detail": str(exc),
            },
        ) from exc
    with Session(engine) as s:
        write_audit(
            s,
            actor_pid=user.pid,
            action="document.upload",
            object_type="document",
            object_id=f"{draft.doc_id}@{draft.version}",
        )
        s.commit()
    return {
        "doc_id": draft.doc_id,
        "version": draft.version,
        "clauses": len(draft.clauses),
        "effective_date": draft.effective_date.isoformat(),
    }


@router.post("/documents")
async def upload_document(
    file: UploadFile,
    category: str = "company_policy",  # company_policy | labor_ministry (v0.2.0)
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    """Direct .docx upload without the review round-trip (kept for tests and
    scripted ingestion). HR | CEO only (v0.2.3: CEO included)."""
    if user.role not in ("hr", "ceo"):
        raise ForbiddenError("document upload is HR/CEO-only")
    import tempfile

    from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider
    from hr_assistant.features.qa.adapters.ingest import ingest_version

    tmp_dir = Path(tempfile.mkdtemp())
    tmp = tmp_dir / (file.filename or "policy.docx")
    tmp.write_bytes(await file.read())
    try:
        parsed = ingest_version(
            tmp,
            engine,
            get_embedding_provider(),
            mark_superseded=True,
            category=category,
            uploaded_by=user.pid,
        )
    except ValueError as exc:
        # FR-KB-02: same content twice -> 409; unparseable -> 422
        duplicate = str(exc).startswith("duplicate content")
        raise HTTPException(
            status_code=409 if duplicate else 422,
            detail={
                "title": "duplicate policy content" if duplicate else "unparseable policy",
                "detail": str(exc),
            },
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


# --- golden set (SRS v0.2.2 FR-GT-01, section 8: GET/POST /api/v1/qa/golden) ----


@router.get("/golden")
def list_golden(
    kind: str | None = None,
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    from hr_assistant.core.errors import ForbiddenError
    from hr_assistant.features.qa.adapters.golden_repo import list_items

    if user.role != "hr":
        raise ForbiddenError("golden set is HR-only")
    return {"items": list_items(engine, kind)}


@router.post("/golden", status_code=201)
def add_golden(
    body: dict,
    engine: Engine = Depends(get_engine),
    user: AuthUser = Depends(get_auth_user),
) -> dict:
    from hr_assistant.core.errors import ForbiddenError
    from hr_assistant.features.qa.adapters.golden_repo import add_item

    if user.role != "hr":
        raise ForbiddenError("golden set is HR-only")
    try:
        return add_item(
            engine,
            question_fa=str(body.get("question_fa", "")).strip(),
            expected_status=str(body.get("expected_status", "unknown")),
            kind=str(body.get("kind", "out_of_scope")),
            gold_chunk_ids=body.get("gold_chunk_ids"),
            gold_answer_fa=body.get("gold_answer_fa"),
            created_by=user.pid,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"title": str(exc)}) from exc
