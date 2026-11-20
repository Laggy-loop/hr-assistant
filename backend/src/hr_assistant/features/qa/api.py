"""QA feature API router (thin: parse → call service → map errors).

Mounted by the app factory under /api/v1 (final path: /api/v1/qa/chat).
Dependencies come from platform helpers (features → platform → core layering).
Business logic lives in service.py — never here (PLATFORM-STANDARDS §4).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.engine import Engine

from hr_assistant.core.errors import AppError

if TYPE_CHECKING:
    from hr_assistant.platform.llm.adapter import LLMAdapter
from hr_assistant.features.qa.schemas import ChatRequest, ChatResponse
from hr_assistant.features.qa.service import answer_question
from hr_assistant.platform.db.session import get_engine
from hr_assistant.platform.llm.adapter import get_llm_adapter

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
    asker = req.asker_pid or _demo_asker_pid()
    try:
        from hr_assistant.features.qa.adapters.embeddings import get_embedding_provider

        answer = answer_question(
            question=req.question,
            asker_pid=asker,
            engine=engine,
            adapter=adapter,
            embedder=get_embedding_provider(),
        )
    except AppError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.to_problem()) from exc
    return ChatResponse(answer=answer)
