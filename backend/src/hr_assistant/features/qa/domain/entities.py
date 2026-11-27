"""Pure domain entities for the QA feature (no I/O, no framework imports)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass
class RetrievedChunk:  # mutable: fusion assigns ranks/score during fuse
    """A retrieved policy clause with its citation metadata (FR-02)."""

    chunk_id: str
    doc_id: str
    doc_title: str
    clause_no: str
    version: str
    category: str  # company_policy | labor_ministry (v0.2.0)
    effective_date: date
    text: str
    dense_rank: int | None = None
    lex_rank: int | None = None
    dense_sim: float | None = None  # cosine similarity (SRS §6.2.2 gate)
    rrf_score: float = 0.0

    def citation_dict(self) -> dict:
        """Citation payload (FR-02): title, clause, version, effective date."""
        return {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "doc_title": self.doc_title,
            "clause_no": self.clause_no,
            "version": self.version,
            "category": self.category,
            "effective_date": self.effective_date.isoformat(),
        }
