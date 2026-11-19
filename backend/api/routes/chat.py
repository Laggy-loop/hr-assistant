"""POST /chat — F1 question endpoint (BUILD-SPEC §8).

DEMO scope (M3): no authentication yet — JWT demo users arrive with RBAC in
M5. The asker defaults to the seeded demo employee so the GATE 1 demo works;
the asker_pid may be overridden in the request body for local testing.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.agents.llm import LLMAdapter, PrivacyViolationError
from backend.api.settings import get_settings
from backend.i18n.fa import MESSAGES_FA
from backend.rag.answer import Answer, answer_question
from backend.rag.embeddings import get_embedding_provider
from backend.db.session import make_engine

router = APIRouter(tags=["chat"])

# DEMO_DEFAULT asker: the synthetic introvert employee (works because the
# generator uses the same dev-default PID_SECRET as the server).
DEMO_ASKER_PID = None  # resolved lazily to avoid import-time side effects


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    asker_pid: str | None = None  # demo override; ignored in favour of JWT in M5


class ChatResponse(BaseModel):
    answer: Answer


def _demo_asker_pid() -> str:
    from backend.agents.pseudonym import pseudonymize

    return pseudonymize("intro")


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    asker = req.asker_pid or _demo_asker_pid()
    try:
        adapter = LLMAdapter()
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=MESSAGES_FA["llm_not_configured_fa"]) from exc
    try:
        answer = answer_question(
            question=req.question, asker_pid=asker, engine=engine,
            adapter=adapter, embedder=get_embedding_provider(),
        )
    except PrivacyViolationError:
        # Should never happen with user questions, but fail closed.
        raise HTTPException(status_code=400, detail=MESSAGES_FA["unknown_answer"])
    return ChatResponse(answer=answer)
