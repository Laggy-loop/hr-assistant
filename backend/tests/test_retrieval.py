"""M2 retrieval pipeline tests (structural; embeddings via the mock provider so
no model download happens in unit tests — AT-F1-01 itself runs in `make eval`
with the real e5 model)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

os.environ.setdefault("EMBED_PROVIDER", "mock")

from alembic import command as alembic_command  # noqa: E402
from alembic import config as alembic_config  # noqa: E402

from backend.db.models import Document  # noqa: E402
from backend.rag.docx_parse import parse_policy_docx  # noqa: E402
from backend.rag.embeddings import MockEmbedding  # noqa: E402
from backend.rag.ingest import chunk_id_for, ingest_version  # noqa: E402
from backend.rag.retrieve import RetrievedChunk, rrf_fuse, retrieve  # noqa: E402
from data.synthetic.generate import DEFAULT_OUT, generate  # noqa: E402

DB_URL = os.environ.get("DATABASE_URL", "postgresql://hr_assistant:hr_assistant_dev@localhost:5432/hr_assistant")


def _db_up() -> bool:
    try:
        create_engine(DB_URL, connect_args={"connect_timeout": 3}).connect().close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="compose Postgres not reachable")


@pytest.fixture(scope="module")
def migrated_engine(tmp_path_factory):
    cfg = alembic_config.Config(str(Path(__file__).parents[2] / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).parents[2] / "backend" / "alembic"))
    # Upgrade to head and LEAVE the shared dev DB at head (no downgrade teardown —
    # the compose DB doubles as the demo DB; synthetic-only data).
    alembic_command.upgrade(cfg, "head")
    yield create_engine(DB_URL)


@pytest.fixture(scope="module")
def corpus(tmp_path_factory) -> Path:
    if (DEFAULT_OUT / "policies").exists():
        return DEFAULT_OUT
    out = tmp_path_factory.mktemp("corpus")
    generate(out_dir=out)
    return out


def test_parse_policy_docx(corpus: Path) -> None:
    parsed = parse_policy_docx(corpus / "policies" / "doc-leave-v1.docx")
    assert parsed.doc_id == "doc-leave"
    assert parsed.version == "v1"
    assert parsed.effective_date.isoformat() == "2026-01-01"
    cmap = parsed.clause_map()
    assert set(cmap) == {"1", "2", "3", "4", "5", "6", "7", "8"}
    assert "26" in cmap["3"]  # v1 value (digits normalized? raw text keeps Persian? raw uses ASCII already)
    assert cmap["3"].startswith("سهمیه‌ی مرخصی")


def test_ingest_supersede_and_active_filter(migrated_engine, corpus: Path) -> None:
    embedder = MockEmbedding()
    # mark_superseded=True makes v1 the ONLY active version of doc-leave,
    # regardless of what a previous test run left behind (DB persists now).
    ingest_version(corpus / "policies" / "doc-leave-v1.docx", migrated_engine, embedder,
                   mark_superseded=True)
    with Session(migrated_engine) as s:
        assert s.get(Document, ("doc-leave", "v1")).status == "active"

    chunks = retrieve("سهمیه مرخصی استحقاقی سالانه چند روز است؟", migrated_engine, embedder)
    assert chunks, "retrieval returned nothing"
    # Scope to doc-leave chunks: the persistent dev DB also holds other active docs.
    leave = [c for c in chunks if c.doc_id == "doc-leave"]
    assert leave, "no doc-leave chunk retrieved"
    assert all(c.version == "v1" for c in leave)
    assert all(c.doc_title == "آیین‌نامه مرخصی‌ها" for c in leave)
    citation = leave[0].citation_dict()
    assert {"chunk_id", "doc_id", "doc_title", "clause_no", "version", "effective_date"} <= set(citation)

    # FR-03: ingest v2 -> v1 superseded, retrieval only sees v2
    ingest_version(corpus / "policies" / "doc-leave-v2.docx", migrated_engine, embedder,
                   mark_superseded=True)
    with Session(migrated_engine) as s:
        assert s.get(Document, ("doc-leave", "v1")).status == "superseded"
        assert s.get(Document, ("doc-leave", "v2")).status == "active"
    chunks = retrieve("سهمیه مرخصی استحقاقی سالانه چند روز است؟", migrated_engine, embedder)
    leave = [c for c in chunks if c.doc_id == "doc-leave"]
    assert leave and all(c.version == "v2" for c in leave)  # active version only
    assert not any(c.version == "v1" for c in chunks if c.doc_id == "doc-leave")


def test_reingest_is_idempotent(migrated_engine, corpus: Path) -> None:
    embedder = MockEmbedding()
    ingest_version(corpus / "policies" / "doc-insurance-v1.docx", migrated_engine, embedder,
                   mark_superseded=False)
    from backend.db.models import Chunk
    with Session(migrated_engine) as s:
        n1 = s.query(Chunk).filter_by(doc_id="doc-insurance", version="v1").count()
    ingest_version(corpus / "policies" / "doc-insurance-v1.docx", migrated_engine, embedder,
                   mark_superseded=False)
    with Session(migrated_engine) as s:
        n2 = s.query(Chunk).filter_by(doc_id="doc-insurance", version="v1").count()
    assert n1 == n2 == 6


def test_chunk_id_format() -> None:
    assert chunk_id_for("doc-leave", "v2", "3") == "doc-leave:v2:ماده-3"


# --- pure RRF fusion ---------------------------------------------------------

def _row(cid: str) -> tuple:
    return (cid, "doc-x", "تیتل", "1", "v1", "2026-01-01", "متن")


def test_rrf_prefers_items_in_both_lists() -> None:
    dense = [_row("a"), _row("b"), _row("c")]
    lex = [_row("b"), _row("d"), _row("a")]
    fused = rrf_fuse(dense, lex, rrf_k=60, k_final=5)
    # b appears in both lists (rank2+rank1) -> should beat a (1+4) and c/d
    assert fused[0].chunk_id == "b"
    assert fused[0].dense_rank == 2 and fused[0].lex_rank == 1


def test_rrf_k_final_truncates() -> None:
    dense = [_row(x) for x in ("a", "b", "c", "d", "e")]
    lex = []
    fused = rrf_fuse(dense, lex, rrf_k=60, k_final=3)
    assert [f.chunk_id for f in fused] == ["a", "b", "c"]


def test_rrf_lex_only_leg() -> None:
    fused = rrf_fuse([], [_row("x"), _row("y")], rrf_k=60, k_final=5)
    assert [f.chunk_id for f in fused] == ["x", "y"]
    assert fused[0].lex_rank == 1 and fused[0].dense_rank is None
