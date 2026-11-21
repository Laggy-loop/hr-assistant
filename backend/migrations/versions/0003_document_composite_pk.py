"""Reshape document/chunk for per-version rows (FR-03): composite PK (doc_id, version).

Destructive on legacy dev data (prototype DBs hold synthetic data only — no
real data may ever exist in this project). Idempotent: no-ops on databases
already created with the composite shape.
"""

from alembic import op
from sqlalchemy import inspect, text

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _pk_columns(bind, table: str) -> list[str]:
    insp = inspect(bind)
    return list(insp.get_pk_constraint(table)["constrained_columns"])


def upgrade() -> None:
    bind = op.get_bind()
    if _pk_columns(bind, "document") == ["doc_id", "version"]:
        return  # already reshaped

    # Legacy single-version shape: clear synthetic dev rows, then reshape.
    bind.execute(text("DELETE FROM chunk"))
    bind.execute(text("DELETE FROM document"))

    bind.execute(text("ALTER TABLE chunk DROP CONSTRAINT IF EXISTS chunk_doc_id_fkey"))
    bind.execute(text("ALTER TABLE document DROP CONSTRAINT document_pkey"))
    bind.execute(text("ALTER TABLE document ADD PRIMARY KEY (doc_id, version)"))
    if "version" not in [c["name"] for c in inspect(bind).get_columns("chunk")]:
        bind.execute(text("ALTER TABLE chunk ADD COLUMN version varchar(16) NOT NULL DEFAULT 'v1'"))
    bind.execute(
        text(
            "ALTER TABLE chunk ADD CONSTRAINT chunk_doc_version_fkey "
            "FOREIGN KEY (doc_id, version) REFERENCES document (doc_id, version)"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    if _pk_columns(bind, "document") == ["doc_id"]:
        return  # already legacy shape

    bind.execute(text("DELETE FROM chunk"))
    bind.execute(text("DELETE FROM document"))
    bind.execute(text("ALTER TABLE chunk DROP CONSTRAINT IF EXISTS chunk_doc_version_fkey"))
    bind.execute(text("ALTER TABLE chunk DROP COLUMN IF EXISTS version"))
    bind.execute(text("ALTER TABLE document DROP CONSTRAINT document_pkey"))
    bind.execute(text("ALTER TABLE document ADD PRIMARY KEY (doc_id)"))
