"""SRS v0.2.2 FR-GRAPH-06: question.trace JSONB (node execution trace for the
Test Console) + question.conversation_id (thread_id per conversation,
FR-GRAPH-04) + escalation.reason code (out_of_scope | weak_retrieval |
ungrounded | llm_error — §6.3).

Idempotent by inspection (no-ops on databases that already have the columns).
"""

from alembic import op
from sqlalchemy import inspect, text

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def _has_column(bind, table: str, column: str) -> bool:
    return column in [c["name"] for c in inspect(bind).get_columns(table)]


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind, "question", "trace"):
        bind.execute(text("ALTER TABLE question ADD COLUMN trace JSONB"))
    if not _has_column(bind, "question", "conversation_id"):
        bind.execute(text("ALTER TABLE question ADD COLUMN conversation_id varchar(64)"))
        bind.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_question_conversation ON question (conversation_id)"
            )
        )
    if not _has_column(bind, "escalation", "reason"):
        bind.execute(text("ALTER TABLE escalation ADD COLUMN reason varchar(32)"))


def downgrade() -> None:
    bind = op.get_bind()
    if _has_column(bind, "escalation", "reason"):
        bind.execute(text("ALTER TABLE escalation DROP COLUMN reason"))
    if _has_column(bind, "question", "conversation_id"):
        bind.execute(text("DROP INDEX IF EXISTS ix_question_conversation"))
        bind.execute(text("ALTER TABLE question DROP COLUMN conversation_id"))
    if _has_column(bind, "question", "trace"):
        bind.execute(text("ALTER TABLE question DROP COLUMN trace"))
