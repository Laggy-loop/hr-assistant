"""Citation verification rules (FR-02, AT-F1-02): pure logic, no I/O.

Every cited chunk_id MUST exist in the retrieved set, and the cited clause
must plausibly support the claim (cheap lexical check — spec §5 step 4; an
optional second LLM check is a cut-first candidate).
"""

from __future__ import annotations

import re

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


# --- SRS v0.2.2 §6.2.5: numbers/dates check --------------------------------------

# Persian ۰-۹ (U+06F0..U+06F9) + Arabic-Indic ٠-٩ (U+0660..U+0669) -> Latin 0-9
_PERSIAN_DIGITS = "\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9"
_ARABIC_DIGITS = "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"
_LATIN_DIGITS = "0123456789"
# NOTE: str.maketrans(a, b) returns ORDINAL-keyed tables — use .translate().
_DIGIT_MAP = str.maketrans(_PERSIAN_DIGITS + _ARABIC_DIGITS, _LATIN_DIGITS + _LATIN_DIGITS)
_NUMBER_RE = re.compile(r"[0-9]+")


def _normalize_digits(text: str) -> str:
    return text.translate(_DIGIT_MAP)


def numbers_supported(text_fa: str, chunks: list[RetrievedChunk]) -> bool:
    """Every number in the answer must appear in a cited chunk (§6.2.5).

    Persian and Latin digits are normalized. `True` when the answer has no
    numbers (nothing to violate)."""
    normalized_answer = _normalize_digits(text_fa)
    numbers = set(_NUMBER_RE.findall(normalized_answer))
    if not numbers:
        return True
    corpus = _normalize_digits(" ".join(c.text for c in chunks))
    missing = [n for n in numbers if n not in corpus]
    return not missing
