"""Knowledge-base taxonomy (v0.2.0): document.category = company_policy |
labor_ministry — citations state WHERE a rule comes from.

Idempotent by inspection (no-ops on databases that already have the column).
"""

from alembic import op
from sqlalchemy import inspect, text

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _has_column(bind, table: str, column: str) -> bool:
    return column in [c["name"] for c in inspect(bind).get_columns(table)]


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind, "document", "category"):
        bind.execute(
            text(
                "ALTER TABLE document ADD COLUMN category varchar(32) "
                "NOT NULL DEFAULT 'company_policy'"
            )
        )
    bind.execute(text("CREATE INDEX IF NOT EXISTS ix_document_category ON document (category)"))


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(text("DROP INDEX IF EXISTS ix_document_category"))
    if _has_column(bind, "document", "category"):
        bind.execute(text("ALTER TABLE document DROP COLUMN category"))
