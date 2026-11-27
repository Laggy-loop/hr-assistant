"""Hybrid retrieval adapter (BUILD-SPEC §5 step 2, FR-01): DB I/O for the two
retrieval legs; fusion itself is pure logic in domain/fusion.py.

- dense: pgvector cosine (HNSW index), query embedded with the query prefix.
- lexical: Postgres tsvector ('simple' config) OR-joined query tokens on the
  normalized text, ranked with ts_rank_cd.
- filters: only ACTIVE document versions (FR-03) — superseded stays for audit.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import text as sql_text
from sqlalchemy.engine import Engine
from sqlalchemy.engine.row import Row

from hr_assistant.core.persian_text import normalize_fa
from hr_assistant.core.settings import load_tunable
from hr_assistant.features.qa.adapters.embeddings import EmbeddingProvider
from hr_assistant.features.qa.domain.entities import RetrievedChunk
from hr_assistant.features.qa.domain.fusion import RRF_K_DEFAULT, rrf_fuse

TOP_K_DENSE_DEFAULT = 20  # DEMO_DEFAULT
TOP_K_LEX_DEFAULT = 20  # DEMO_DEFAULT
TOP_K_FINAL_DEFAULT = 8  # DEMO_DEFAULT


def load_retrieval_config() -> dict:
    return load_tunable("retrieval.yaml")


def _lexical_query_tokens(normalized_query: str) -> str:
    """OR-joined tsquery string — AND semantics would miss clause text on filler words."""
    tokens = [t for t in normalized_query.split() if len(t) >= 2]
    if not tokens:
        return ""
    return " | ".join(tokens)


def retrieve(
    query: str,
    engine: Engine,
    embedder: EmbeddingProvider,
    top_k: int | None = None,
    cfg: dict | None = None,
    role: str | None = None,
) -> list[RetrievedChunk]:
    """`role` (when given) filters categories through kb_access (SRS §4.2)."""
    cfg = cfg or load_retrieval_config()
    r = cfg.get("retrieval", {})
    rrf_k = int(r.get("rrf_k", RRF_K_DEFAULT))
    k_dense = int(r.get("top_k_dense", TOP_K_DENSE_DEFAULT))
    k_lex = int(r.get("top_k_lexical", TOP_K_LEX_DEFAULT))
    k_final = int(top_k or r.get("top_k_final", TOP_K_FINAL_DEFAULT))

    normalized = normalize_fa(query)

    # --- dense leg (pgvector cosine; only active versions) ---
    qvec = embedder.embed_query(normalized)
    vec_literal = "[" + ",".join(f"{x:.6f}" for x in qvec) + "]"
    role_filter = ""
    params: dict = {"qvec": vec_literal, "k": k_dense}
    if role is not None:
        # SRS §4.2: kb_access decides which categories this role may read
        role_filter = (
            " AND EXISTS (SELECT 1 FROM kb_access k "
            "WHERE k.category = d.category AND k.role = :role)"
        )
        params["role"] = role

    dense_sql = sql_text(
        f"""
        SELECT c.chunk_id, c.doc_id, d.title, c.clause_no, d.version, d.category, d.effective_date, c.text,
               1 - (c.embedding <=> CAST(:qvec AS vector)) AS sim
        FROM chunk c JOIN document d ON d.doc_id = c.doc_id AND d.version = c.version
        WHERE d.status = 'active' AND c.embedding IS NOT NULL{role_filter}
        ORDER BY c.embedding <=> CAST(:qvec AS vector)
        LIMIT :k
        """
    )
    with engine.connect() as conn:
        # SRS §4.3: refuse mixed-embed-model retrieval with a clear error
        models = {
            r[0]
            for r in conn.execute(
                sql_text("SELECT DISTINCT embed_model FROM chunk WHERE embed_model IS NOT NULL")
            ).all()
        }
        if len(models) > 1:
            raise ValueError(
                "mixed embed_model values in chunk table "
                f"({', '.join(sorted(models))}) - re-ingest with one EMBED_MODEL"
            )

        dense_rows_with_sim: Sequence[Row] = conn.execute(dense_sql, params).all()
        dense_sims = {r[0]: float(r[8]) for r in dense_rows_with_sim}
        dense_rows = [tuple(r[:8]) for r in dense_rows_with_sim]  # rrf row shape

        # --- lexical leg (tsvector OR query; only active versions) ---
        lex_rows: Sequence[Row] = ()
        tsq = _lexical_query_tokens(normalized)
        if tsq:
            lex_sql = sql_text(
                f"""
                SELECT c.chunk_id, c.doc_id, d.title, c.clause_no, d.version, d.category, d.effective_date, c.text
                FROM chunk c JOIN document d ON d.doc_id = c.doc_id AND d.version = c.version
                WHERE d.status = 'active' AND c.text_tsv @@ to_tsquery('simple', :tsq){role_filter}
                ORDER BY ts_rank_cd(c.text_tsv, to_tsquery('simple', :tsq)) DESC
                LIMIT :k
                """
            )
            lex_rows = tuple(
                conn.execute(
                    lex_sql, {"tsq": tsq, "k": k_lex, **({"role": role} if role else {})}
                ).all()
            )

    fused = rrf_fuse(dense_rows, lex_rows, rrf_k, k_final)
    for c in fused:
        c.dense_sim = dense_sims.get(c.chunk_id)
    return fused
