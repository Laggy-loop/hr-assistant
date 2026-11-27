"""SRS v0.2.2 §4.2 + §7.3: KB provenance (source_sha256, uploaded_by, token_count,
embed_model), question audit columns (grounding, llm_model, llm_latency_ms,
prompt_version), golden_item table, kb_access table.

Idempotent by inspection; the NEW tables use CREATE TABLE IF NOT EXISTS +
idempotent INSERTs (a cached Inspector reports stale has_table results mid-chain).
"""

from alembic import op
from sqlalchemy import inspect, text

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def _has_column(bind, table: str, column: str) -> bool:
    return column in [c["name"] for c in inspect(bind).get_columns(table)]


def _has_table(bind, table: str) -> bool:
    return inspect(bind).has_table(table)


def upgrade() -> None:
    bind = op.get_bind()

    if not _has_column(bind, "document", "source_sha256"):
        bind.execute(text("ALTER TABLE document ADD COLUMN source_sha256 varchar(64)"))
        bind.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ux_document_sha "
                "ON document (source_sha256) WHERE source_sha256 IS NOT NULL"
            )
        )
    if not _has_column(bind, "document", "uploaded_by"):
        bind.execute(text("ALTER TABLE document ADD COLUMN uploaded_by varchar(64)"))
    if not _has_column(bind, "chunk", "token_count"):
        bind.execute(text("ALTER TABLE chunk ADD COLUMN token_count integer"))
    if not _has_column(bind, "chunk", "embed_model"):
        bind.execute(text("ALTER TABLE chunk ADD COLUMN embed_model varchar(128)"))

    if not _has_column(bind, "question", "grounding"):
        bind.execute(text("ALTER TABLE question ADD COLUMN grounding JSONB"))
    if not _has_column(bind, "question", "llm_model"):
        bind.execute(text("ALTER TABLE question ADD COLUMN llm_model varchar(128)"))
    if not _has_column(bind, "question", "llm_latency_ms"):
        bind.execute(text("ALTER TABLE question ADD COLUMN llm_latency_ms integer"))
    if not _has_column(bind, "question", "prompt_version"):
        bind.execute(text("ALTER TABLE question ADD COLUMN prompt_version varchar(32)"))

    # NOTE: no _has_table() guard here - SQLAlchemy's cached Inspector reports
    # stale results mid-chain on a fresh full upgrade; IF NOT EXISTS + an
    # idempotent INSERT is deterministic instead.
    bind.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS golden_item (
                    id           varchar(64) PRIMARY KEY,
                    question_fa  text        NOT NULL,
                    expected_status varchar(16) NOT NULL,
                    gold_chunk_ids text[]     NOT NULL DEFAULT '{}',
                    gold_answer_fa  text,
                    category     varchar(32) NOT NULL DEFAULT 'company_policy',
                    kind         varchar(16) NOT NULL,
                    created_by   varchar(64),
                    created_at   timestamptz NOT NULL DEFAULT now()
                )
                """
            )
        )

    bind.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS kb_access (
                category varchar(32) NOT NULL,
                role     varchar(16) NOT NULL,
                PRIMARY KEY (category, role)
            )
            """
        )
    )
    bind.execute(
        text(
            "INSERT INTO kb_access (category, role) VALUES "
            "('company_policy', 'employee'), ('company_policy', 'manager'), "
            "('company_policy', 'hr'), ('company_policy', 'ceo'), "
            "('labor_ministry', 'employee'), ('labor_ministry', 'manager'), "
            "('labor_ministry', 'hr'), ('labor_ministry', 'ceo') "
            "ON CONFLICT DO NOTHING"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(text("DROP TABLE IF EXISTS kb_access"))
    bind.execute(text("DROP TABLE IF EXISTS golden_item"))
    if _has_column(bind, "question", "prompt_version"):
        bind.execute(text("ALTER TABLE question DROP COLUMN prompt_version"))
    if _has_column(bind, "question", "llm_latency_ms"):
        bind.execute(text("ALTER TABLE question DROP COLUMN llm_latency_ms"))
    if _has_column(bind, "question", "llm_model"):
        bind.execute(text("ALTER TABLE question DROP COLUMN llm_model"))
    if _has_column(bind, "question", "grounding"):
        bind.execute(text("ALTER TABLE question DROP COLUMN grounding"))
    if _has_column(bind, "chunk", "embed_model"):
        bind.execute(text("ALTER TABLE chunk DROP COLUMN embed_model"))
    if _has_column(bind, "chunk", "token_count"):
        bind.execute(text("ALTER TABLE chunk DROP COLUMN token_count"))
    if _has_column(bind, "document", "uploaded_by"):
        bind.execute(text("ALTER TABLE document DROP COLUMN uploaded_by"))
    if _has_column(bind, "document", "source_sha256"):
        bind.execute(text("DROP INDEX IF EXISTS ux_document_sha"))
        bind.execute(text("ALTER TABLE document DROP COLUMN source_sha256"))
