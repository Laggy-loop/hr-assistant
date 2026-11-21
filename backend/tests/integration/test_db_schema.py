"""Schema tests against the compose Postgres (skipped when no DB is reachable).

Covers M1 "DB schema + migrations": alembic upgrade/downgrade round-trip, all
BUILD-SPEC §3 tables exist, and the chunk embedding column is pgvector.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text

EXPECTED_TABLES = {
    "team",
    "person",
    "person_identity",
    "document",
    "chunk",
    "question",
    "answer",
    "escalation",
    "signal_event",
    "baseline",
    "alert",
    "alert_feedback",
    "checkin",
    "notice_ack",
    "audit_log",
}


def _db_url() -> str:
    return os.environ.get(
        "DATABASE_URL", "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_assistant"
    )


def _db_reachable(url: str) -> bool:
    try:
        engine = create_engine(url, connect_args={"connect_timeout": 3})
        with engine.connect():
            return True
    except Exception:
        return False


DB_UP = _db_reachable(_db_url())
pytestmark = pytest.mark.skipif(not DB_UP, reason="compose Postgres not reachable (make dev first)")


def _alembic_cfg():
    from alembic import config as alembic_config

    os.environ["DATABASE_URL"] = _db_url()
    backend_dir = Path(__file__).parents[2]
    cfg = alembic_config.Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    return cfg


@pytest.fixture()
def migrated_db():
    from alembic import command as alembic_command

    cfg = _alembic_cfg()
    alembic_command.upgrade(cfg, "head")
    yield _db_url()
    # Leave the shared dev DB at head (synthetic-only demo data; no downgrade).


def test_migration_creates_all_spec_tables(migrated_db: str) -> None:
    engine = create_engine(migrated_db)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    missing = EXPECTED_TABLES - tables
    assert not missing, f"missing tables after migration: {sorted(missing)}"


def test_chunk_embedding_is_pgvector(migrated_db: str) -> None:
    engine = create_engine(migrated_db)
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT udt_name FROM information_schema.columns "
                "WHERE table_name='chunk' AND column_name='embedding'"
            )
        ).fetchone()
    assert row is not None, "chunk.embedding column missing"
    assert row[0] == "vector"


def test_migration_is_reversible(tmp_path) -> None:
    """Full down/up round-trip on a THROWAWAY database - the shared dev DB
    must never be wiped by this test (other modules seed it)."""
    import os

    from alembic import command as alembic_command
    from sqlalchemy import text as sql_text

    # admin connection: same credentials as DATABASE_URL but the maintenance DB
    base_url = _db_url()
    admin_url = base_url.rsplit("/", 1)[0] + "/postgres"
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(sql_text("DROP DATABASE IF EXISTS hr_reversible"))
        conn.execute(sql_text("CREATE DATABASE hr_reversible"))

    saved_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = admin_url.rsplit("/", 1)[0] + "/hr_reversible"
    try:
        cfg = _alembic_cfg()
        alembic_command.downgrade(cfg, "base")
        alembic_command.upgrade(cfg, "head")
        inspector = inspect(create_engine(os.environ["DATABASE_URL"]))
        assert "person" in inspector.get_table_names()
    finally:
        if saved_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = saved_url
        # terminate leftover connections before dropping (alembic pools keep them)
        with admin.connect() as conn:
            conn.execute(
                sql_text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = 'hr_reversible' AND pid <> pg_backend_pid()"
                )
            )
            conn.execute(sql_text("DROP DATABASE IF EXISTS hr_reversible"))


def test_person_roundtrip_with_vector(migrated_db: str) -> None:
    from sqlalchemy.orm import sessionmaker

    from hr_assistant.platform.db.models import Chunk, Document, Person
    from hr_assistant.platform.db.session import make_engine

    engine = make_engine(_db_url())
    Session = sessionmaker(bind=engine)
    with Session() as s:
        p = Person(pid="p-test00000000001", role="employee", sensitivity="normal", status="formal")
        d = Document(
            doc_id="doc-test1",
            version="v1",
            title="آیین‌نامه آزمایشی",
            doc_type="leave",
            effective_date="2026-01-01",
            status="active",
        )
        # No ORM relationships are declared, so flush parents explicitly
        # (default flush is alphabetical by mapper, chunk before document).
        s.add_all([p, d])
        s.flush()
        vec = [0.01] * 1024
        c = Chunk(
            chunk_id="ch-test1",
            doc_id="doc-test1",
            version="v1",
            clause_no="1",
            text="ماده ۱",
            text_normalized="ماده 1",
            embedding=vec,
        )
        s.add(c)
        s.commit()
        got = s.get(Chunk, "ch-test1")
        assert got is not None and len(got.embedding) == 1024
        s.delete(c)
        s.delete(d)
        s.delete(p)
        s.commit()
