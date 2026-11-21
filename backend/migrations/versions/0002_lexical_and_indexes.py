"""Add lexical column + indexes for hybrid retrieval (M2).

- chunk.text_tsv: generated tsvector ('simple' config) over normalized text —
  exact-Persian-config remains open (spec §7.8.2); revisit via eval (T1).
- GIN index on text_tsv, HNSW index on embedding (vector_cosine_ops).

Idempotent by inspection: on databases created fresh with 0001 (whose
create_all already includes current model columns) the column add is skipped.
"""

from alembic import op
from sqlalchemy import inspect, text

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _has_column(bind, table: str, column: str) -> bool:
    insp = inspect(bind)
    return column in [c["name"] for c in insp.get_columns(table)]


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind, "chunk", "text_tsv"):
        bind.execute(
            text(
                "ALTER TABLE chunk ADD COLUMN text_tsv tsvector "
                "GENERATED ALWAYS AS (to_tsvector('simple', coalesce(text_normalized, ''))) STORED"
            )
        )
    bind.execute(text("CREATE INDEX IF NOT EXISTS ix_chunk_text_tsv ON chunk USING gin (text_tsv)"))
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_chunk_embedding_hnsw ON chunk "
            "USING hnsw (embedding vector_cosine_ops)"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(text("DROP INDEX IF EXISTS ix_chunk_embedding_hnsw"))
    bind.execute(text("DROP INDEX IF EXISTS ix_chunk_text_tsv"))
    bind.execute(text("ALTER TABLE chunk DROP COLUMN IF EXISTS text_tsv"))
