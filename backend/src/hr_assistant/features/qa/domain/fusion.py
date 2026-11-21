"""Reciprocal Rank Fusion over the dense and lexical ranked lists (FR-01)."""

from __future__ import annotations

from collections.abc import Sequence

from hr_assistant.features.qa.domain.entities import RetrievedChunk

RRF_K_DEFAULT = 60  # DEMO_DEFAULT — not validated; calibrate in pilot


def rrf_fuse(
    dense_rows: Sequence[tuple], lex_rows: Sequence[tuple], rrf_k: int, k_final: int
) -> list[RetrievedChunk]:
    """Fuse two ranked lists (rank-1 first). Rows are DB tuples:
    (chunk_id, doc_id, title, clause_no, version, category, effective_date, text)."""
    by_id: dict[str, RetrievedChunk] = {}

    def upsert(row: tuple, rank_attr: str, rank: int) -> None:  # noqa: ANN001
        chunk_id, doc_id, title, clause_no, version, category, effective_date, body = row
        rec = by_id.get(chunk_id)
        if rec is None:
            rec = RetrievedChunk(
                chunk_id=chunk_id,
                doc_id=doc_id,
                doc_title=title,
                clause_no=clause_no,
                version=version,
                category=category,
                effective_date=effective_date,
                text=body,
            )
            by_id[chunk_id] = rec
        setattr(rec, rank_attr, rank)
        rec.rrf_score += 1.0 / (rrf_k + rank)

    for rank, row in enumerate(dense_rows, start=1):
        upsert(row, "dense_rank", rank)
    for rank, row in enumerate(lex_rows, start=1):
        upsert(row, "lex_rank", rank)

    return sorted(by_id.values(), key=lambda c: c.rrf_score, reverse=True)[:k_final]
