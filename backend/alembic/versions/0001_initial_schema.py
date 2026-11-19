"""Initial schema: all BUILD-SPEC §3 tables.

Revision ID: 0001
Revises:
Create Date: 2026-11-19

Metadata-driven (create_all from backend.db.models) so the models stay the
single source of truth; the prototype's migrations begin here. pgvector's
extension is ensured explicitly for environments without the compose init
script.
"""

from alembic import op
from sqlalchemy import create_engine

from backend.db.models import Base

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    from sqlalchemy import text

    bind = op.get_bind()
    bind.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind)


def downgrade() -> None:
    from sqlalchemy import text

    bind = op.get_bind()
    Base.metadata.drop_all(bind)
    bind.execute(text("DROP EXTENSION IF EXISTS vector"))
