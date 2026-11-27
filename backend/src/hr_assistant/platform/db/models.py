"""SQLAlchemy 2 models for the full BUILD-SPEC §3 domain model.

Status/enum-like columns are plain strings; allowed values are enforced at the
service layer via Pydantic (avoids native-PG-enum migration friction in the
prototype). `chunk.embedding` is pgvector(1024) — BGE-M3 dense dimension.
"""

from __future__ import annotations

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

BGE_M3_DENSE_DIM = 1024


class Base(DeclarativeBase):
    pass


class Team(Base):
    """Minimal team table; `person.team_id` needs a referential target (BUILD-SPEC §3)."""

    __tablename__ = "team"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))


class Person(Base):
    # Allowed values: role employee|manager|hr|ceo; sensitivity low|normal|high;
    # status formal|informal (self-declared scope; see BUILD-SPEC §3).
    __tablename__ = "person"

    pid: Mapped[str] = mapped_column(String(64), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))
    team_id: Mapped[str | None] = mapped_column(ForeignKey("team.id"), nullable=True)
    manager_pid: Mapped[str | None] = mapped_column(ForeignKey("person.pid"), nullable=True)
    sensitivity: Mapped[str] = mapped_column(String(8), default="normal")
    status: Mapped[str] = mapped_column(String(8), default="formal")
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class PersonIdentity(Base):
    """Display names live here only — never joined into anything sent to an LLM."""

    __tablename__ = "person_identity"

    pid: Mapped[str] = mapped_column(ForeignKey("person.pid"), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200))


class Document(Base):
    # One row PER VERSION (FR-03 keeps superseded versions for audit), so the
    # PK is composite: (doc_id, version). status: active|superseded.
    __tablename__ = "document"

    doc_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    version: Mapped[str] = mapped_column(String(16), primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    doc_type: Mapped[str] = mapped_column(
        String(64)
    )  # leave|insurance|benefits|labor|minutes|other
    # Knowledge-base category (v0.2.0): company_policy | labor_ministry —
    # citations state WHERE a rule comes from.
    category: Mapped[str] = mapped_column(String(32), default="company_policy")
    effective_date: Mapped[date] = mapped_column(Date)
    # SRS v0.2.2 FR-KB-02: same content twice -> 409; provenance
    source_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    uploaded_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active")


class Chunk(Base):
    # version column + composite FK to document (doc rows are per-version, FR-03).
    __tablename__ = "chunk"
    __table_args__ = (
        ForeignKeyConstraint(["doc_id", "version"], ["document.doc_id", "document.version"]),
    )

    chunk_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(64))
    version: Mapped[str] = mapped_column(String(16))
    clause_no: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(Text)
    text_normalized: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Generated lexical column ('simple' config) + GIN index — see migration 0002.
    text_tsv: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('simple', coalesce(text_normalized, ''))", persisted=True),
        nullable=True,
    )
    embedding: Mapped[list[float]] = mapped_column(Vector(BGE_M3_DENSE_DIM), nullable=True)
    # SRS v0.2.2 §4.2/§4.3: token count + the embedding model that made the
    # vector — mixed-model retrieval is refused with a clear error.
    token_count: Mapped[int | None] = mapped_column(nullable=True)
    embed_model: Mapped[str | None] = mapped_column(String(128), nullable=True)


class Question(Base):
    # answer_status: answered|unknown|escalated (FR-01..FR-04)
    __tablename__ = "question"

    q_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    asker_pid: Mapped[str] = mapped_column(ForeignKey("person.pid"))
    text: Mapped[str] = mapped_column(Text)
    answer_status: Mapped[str] = mapped_column(String(16), default="answered")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # SRS v0.2.2 FR-GRAPH-04/06: per-conversation thread id + node trace for the
    # Test Console (list of {node, ms, outcome}).
    conversation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    trace: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # SRS v0.2.2 §4.2/§7.3: grounding detail + which model/prompt produced it
    grounding: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    llm_latency_ms: Mapped[int | None] = mapped_column(nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(32), nullable=True)


class Answer(Base):
    """One answer per question; PK = q_id (BUILD-SPEC §3 has no separate id)."""

    __tablename__ = "answer"

    q_id: Mapped[str] = mapped_column(ForeignKey("question.q_id"), primary_key=True)
    text_fa: Mapped[str] = mapped_column(Text)
    citations: Mapped[dict] = mapped_column(JSONB, default=list)  # list of Citation dicts
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class Escalation(Base):
    """One escalation per question; PK = q_id (BUILD-SPEC §3)."""

    __tablename__ = "escalation"

    q_id: Mapped[str] = mapped_column(ForeignKey("question.q_id"), primary_key=True)
    summary: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="open")
    # SRS v0.2.2 §6.3: out_of_scope | weak_retrieval | ungrounded | llm_error
    reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SignalEvent(Base):
    # type: task_slip|meeting_participation|checkin_observation|leave
    # (repeat_question / office_presence exist but flags default OFF — FR-06)
    __tablename__ = "signal_event"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    pid: Mapped[str] = mapped_column(ForeignKey("person.pid"))
    type: Mapped[str] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(64))  # synthetic|clickup|minutes|checkin
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    value: Mapped[dict] = mapped_column(JSONB)  # numeric or structured payload


class Baseline(Base):
    # confidence: low|medium|high (FR-07)
    __tablename__ = "baseline"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    pid: Mapped[str] = mapped_column(ForeignKey("person.pid"))
    signal_type: Mapped[str] = mapped_column(String(64))
    params: Mapped[dict] = mapped_column(JSONB)
    confidence: Mapped[str] = mapped_column(String(8), default="low")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Alert(Base):
    # tier: A|B|C (FR-10); status: pending_hr|visible|closed
    __tablename__ = "alert"

    alert_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    pid: Mapped[str] = mapped_column(ForeignKey("person.pid"))
    tier: Mapped[str] = mapped_column(String(1))
    evidence: Mapped[dict] = mapped_column(JSONB, default=list)  # list of EvidenceItem dicts
    explanation_fa: Mapped[str] = mapped_column(Text)
    suggested_response_fa: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending_hr")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AlertFeedback(Base):
    # label: useful|not_relevant (FR-11)
    __tablename__ = "alert_feedback"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    alert_id: Mapped[str] = mapped_column(ForeignKey("alert.alert_id"))
    by_pid: Mapped[str] = mapped_column(ForeignKey("person.pid"))
    label: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Checkin(Base):
    # observation: enum + short note (PRD FR-09); week = ISO week label e.g. "2026-W47"
    __tablename__ = "checkin"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    manager_pid: Mapped[str] = mapped_column(ForeignKey("person.pid"))
    pid: Mapped[str] = mapped_column(ForeignKey("person.pid"))
    observation: Mapped[str] = mapped_column(String(16))  # positive|neutral|concerning
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    week: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NoticeAck(Base):
    """Hybrid transparency notice acks (FR-15)."""

    __tablename__ = "notice_ack"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    pid: Mapped[str] = mapped_column(ForeignKey("person.pid"))
    notice_version: Mapped[str] = mapped_column(String(16))
    acked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    """Append-only audit log (FR-14). App code must never UPDATE/DELETE rows here."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    actor_pid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action: Mapped[str] = mapped_column(String(64))
    object_type: Mapped[str] = mapped_column(String(64))
    object_id: Mapped[str] = mapped_column(String(64))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AppUser(Base):
    """Local identity account (SRS v0.2.2 FR-AUTH-01). ERP/Saman sources swap
    in behind platform/identity ports later; username/password live ONLY here."""

    __tablename__ = "app_user"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    pid: Mapped[str] = mapped_column(ForeignKey("person.pid"))
    role: Mapped[str] = mapped_column(String(16))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RevokedToken(Base):
    """JWT jti denylist (FR-AUTH-04): refresh rotation + logout revoke."""

    __tablename__ = "revoked_token"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    revoked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GoldenItem(Base):
    """Ground-truth set for eval + HR-added items (SRS v0.2.2 §4.2 FR-GT-01).

    kind: in_scope | out_of_scope | adversarial | personal (FR-GT-02)."""

    __tablename__ = "golden_item"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    question_fa: Mapped[str] = mapped_column(Text)
    expected_status: Mapped[str] = mapped_column(String(16))  # answered | unknown
    gold_chunk_ids: Mapped[list] = mapped_column(ARRAY(Text), default=list)
    gold_answer_fa: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(32), default="company_policy")
    kind: Mapped[str] = mapped_column(String(16))
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KbAccess(Base):
    """Which roles may retrieve which knowledge-base category (SRS §4.2).
    Default: every role reads both categories; retrieval SQL joins this."""

    __tablename__ = "kb_access"

    category: Mapped[str] = mapped_column(String(32), primary_key=True)
    role: Mapped[str] = mapped_column(String(16), primary_key=True)
