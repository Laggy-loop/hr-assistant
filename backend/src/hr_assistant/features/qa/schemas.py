"""API schemas for the QA feature (PLATFORM-STANDARDS §3: separate from ORM
and domain models). Citation/Answer shapes follow BUILD-SPEC §5."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class Citation(BaseModel):
    chunk_id: str
    doc_id: str
    doc_title: str
    clause_no: str
    version: str
    category: str = "company_policy"
    effective_date: date


class Answer(BaseModel):
    status: Literal["answered", "unknown", "escalated"]
    text_fa: str
    citations: list[Citation] = Field(default_factory=list)
    escalation_id: str | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    asker_pid: str | None = None  # demo override; replaced by JWT identity in M5
    conversation_id: str | None = None  # FR-GRAPH-04: thread key; server creates if missing


class ChatResponse(BaseModel):
    answer: Answer
    q_id: str | None = None
    conversation_id: str | None = None
