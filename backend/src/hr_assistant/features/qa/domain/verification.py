"""Citation verification rules (FR-02, AT-F1-02): pure logic, no I/O.

Every cited chunk_id MUST exist in the retrieved set, and the cited clause
must plausibly support the claim (cheap lexical check — spec §5 step 4; an
optional second LLM check is a cut-first candidate).
"""

from __future__ import annotations

from hr_assistant.core.persian_text import normalize_fa
from hr_assistant.features.qa.domain.entities import RetrievedChunk

# DEMO_DEFAULT heuristics — not validated; calibrate in pilot.
SUPPORT_MIN_TOKEN_OVERLAP = 2

_FA_STOPWORDS = {
    "از",
    "به",
    "با",
    "در",
    "که",
    "را",
    "است",
    "برای",
    "هر",
    "و",
    "یا",
    "تا",
    "این",
    "آن",
    "های",
    "می",
    "شده",
    "شود",
    "باید",
    "قابل",
    "بر",
    "نیز",
    "اما",
}


class VerificationError(RuntimeError):
    """A generated answer failed citation verification."""


def significant_tokens(text: str) -> set[str]:
    return {t for t in normalize_fa(text).split() if len(t) >= 3 and t not in _FA_STOPWORDS}


def verify_citations(llm_out: dict, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Return the verified citation chunks; raise VerificationError otherwise."""
    by_id = {c.chunk_id: c for c in chunks}
    cited_ids = llm_out.get("cited_chunk_ids", [])
    text_fa = llm_out.get("text_fa", "")
    answer_tokens = significant_tokens(text_fa)

    verified: list[RetrievedChunk] = []
    for cid in cited_ids:
        chunk = by_id.get(cid)
        if chunk is None:
            raise VerificationError(
                f"fabricated chunk_id {cid!r} not in retrieved set {sorted(by_id)}"
            )
        overlap = significant_tokens(chunk.text) & answer_tokens
        mentions_clause = f"ماده {chunk.clause_no}" in normalize_fa(text_fa)
        if len(overlap) < SUPPORT_MIN_TOKEN_OVERLAP and not mentions_clause:
            raise VerificationError(
                f"cited chunk {cid!r} does not support the claim (overlap={sorted(overlap)[:5]})"
            )
        verified.append(chunk)
    return verified
