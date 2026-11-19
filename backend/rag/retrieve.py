"""Hybrid retrieval (BUILD-SPEC §5 step 2, FR-01): dense + lexical + RRF fusion.

- dense: pgvector cosine (HNSW index), query embedded with the query prefix.
- lexical: Postgres tsvector ('simple' config) OR-joined query tokens on the
  normalized text, ranked with ts_rank_cd.
- fusion: Reciprocal Rank Fusion (rrf_k from config/retrieval.yaml, DEMO_DEFAULT).
- filters: only ACTIVE document versions (FR-03) — superseded stays for audit.

Every returned chunk carries the metadata needed for a verifiable citation
(doc title, clause_no, version, effective_date — FR-02).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import yaml
from sqlalchemy import text as sql_text
from sqlalchemy.engine import Engine

from backend.rag.embeddings import EmbeddingProvider
from backend.rag.normalizer import normalize_fa

RRF_K_DEFAULT = 60  # DEMO_DEFAULT — not validated; calibrate in pilot
TOP_K_DENSE_DEFAULT = 20  # DEMO_DEFAULT
TOP_K_LEX_DEFAULT = 20  # DEMO_DEFAULT
TOP_K_FINAL_DEFAULT = 8  # DEMO_DEFAULT


@dataclass
class RetrievedChunk:
    chunk_id: str
    doc_id: str
    doc_title: str
    clause_no: str
    version: str
    effective_date: date
    text: str
    dense_rank: int | None = None
    lex_rank: int | None = None
    rrf_score: float = 0.0

    def citation_dict(self) -> dict:
        """Citation payload (FR-02): title, clause, version, effective date."""
        return {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "doc_title": self.doc_title,
            "clause_no": self.clause_no,
            "version": self.version,
            "effective_date": self.effective_date.isoformat(),
        }


def load_retrieval_config(path: str | None = None) -> dict:
    import pathlib

    cfg_path = pathlib.Path(path or pathlib.Path(__file__).parents[2] / "config" / "retrieval.yaml")
    if cfg_path.exists():
        return yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    return {}


def _lexical_query_tokens(normalized_query: str) -> str:
    """OR-joined tsquery string — AND semantics would miss clause text on filler words."""
    tokens = [t for t in normalized_query.split() if len(t) >= 2]
    if not tokens:
        return ""
    return " | ".join(tokens)


def rrf_fuse(dense_rows: list, lex_rows: list, rrf_k: int, k_final: int) -> list[RetrievedChunk]:
    """Reciprocal Rank Fusion over the two ranked lists (pure function; unit-tested)."""
    by_id: dict[str, RetrievedChunk] = {}

    def upsert(row, rank_attr: str, rank: int) -> None:
        chunk_id, doc_id, title, clause_no, version, effective_date, body = row
        rec = by_id.get(chunk_id)
        if rec is None:
            rec = RetrievedChunk(
                chunk_id=chunk_id, doc_id=doc_id, doc_title=title, clause_no=clause_no,
                version=version, effective_date=effective_date, text=body,
            )
            by_id[chunk_id] = rec
        setattr(rec, rank_attr, rank)
        rec.rrf_score += 1.0 / (rrf_k + rank)

    for rank, row in enumerate(dense_rows, start=1):
        upsert(row, "dense_rank", rank)
    for rank, row in enumerate(lex_rows, start=1):
        upsert(row, "lex_rank", rank)

    return sorted(by_id.values(), key=lambda c: c.rrf_score, reverse=True)[:k_final]


def retrieve(
    query: str,
    engine: Engine,
    embedder: EmbeddingProvider,
    top_k: int | None = None,
    cfg: dict | None = None,
) -> list[RetrievedChunk]:
    cfg = cfg or load_retrieval_config()
    r = cfg.get("retrieval", {}) if cfg else {}
    rrf_k = int(r.get("rrf_k", RRF_K_DEFAULT))
    k_dense = int(r.get("top_k_dense", TOP_K_DENSE_DEFAULT))
    k_lex = int(r.get("top_k_lexical", TOP_K_LEX_DEFAULT))
    k_final = int(top_k or r.get("top_k_final", TOP_K_FINAL_DEFAULT))

    normalized = normalize_fa(query)

    # --- dense leg (pgvector cosine; only active versions) ---
    qvec = embedder.embed_query(normalized)
    vec_literal = "[" + ",".join(f"{x:.6f}" for x in qvec) + "]"
    dense_sql = sql_text(
        """
        SELECT c.chunk_id, c.doc_id, d.title, c.clause_no, d.version, d.effective_date, c.text
        FROM chunk c JOIN document d ON d.doc_id = c.doc_id AND d.version = c.version
        WHERE d.status = 'active' AND c.embedding IS NOT NULL
        ORDER BY c.embedding <=> CAST(:qvec AS vector)
        LIMIT :k
        """
    )
    with engine.connect() as conn:
        dense_rows = conn.execute(dense_sql, {"qvec": vec_literal, "k": k_dense}).all()

        # --- lexical leg (tsvector OR query; only active versions) ---
        lex_rows: list = []
        tsq = _lexical_query_tokens(normalized)
        if tsq:
            lex_sql = sql_text(
                """
                SELECT c.chunk_id, c.doc_id, d.title, c.clause_no, d.version, d.effective_date, c.text
                FROM chunk c JOIN document d ON d.doc_id = c.doc_id AND d.version = c.version
                WHERE d.status = 'active' AND c.text_tsv @@ to_tsquery('simple', :tsq)
                ORDER BY ts_rank_cd(c.text_tsv, to_tsquery('simple', :tsq)) DESC
                LIMIT :k
                """
            )
            lex_rows = conn.execute(lex_sql, {"tsq": tsq, "k": k_lex}).all()

    return rrf_fuse(dense_rows, lex_rows, rrf_k, k_final)
