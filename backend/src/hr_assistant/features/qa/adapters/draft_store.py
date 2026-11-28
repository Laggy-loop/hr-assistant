"""Upload draft store (v0.2.3-alpha): the review-before-register step.

POST /documents/preview parses the file and stores a DRAFT; the reviewer
(HR/CEO) checks the extracted text in the UI, then POST /documents/confirm
commits it. Drafts live in-process (single-process alpha) with a TTL and are
NEVER auto-registered — nothing enters the knowledge base unreviewed.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import date

DRAFT_TTL_S = 1800  # 30 min

_DRAFTS: dict[str, Draft] = {}


@dataclass
class Draft:
    filename: str
    doc_id: str
    version: str
    title: str
    category: str
    effective_date: date
    clauses: list  # ParsedClause-like
    source_sha256: str
    created_at: float = field(default_factory=time.time)

    def text_preview(self, max_chars: int = 4000) -> str:
        parts = [f"[ماده/صفحه {c.clause_no}] {c.text}" for c in self.clauses]
        joined = "\n\n".join(parts)
        return joined[:max_chars] + ("…" if len(joined) > max_chars else "")


def save_draft(draft: Draft) -> str:
    _cleanup()
    draft_id = f"draft-{uuid.uuid4().hex[:12]}"
    _DRAFTS[draft_id] = draft
    return draft_id


def get_draft(draft_id: str) -> Draft | None:
    _cleanup()
    return _DRAFTS.get(draft_id)


def pop_draft(draft_id: str) -> Draft | None:
    _cleanup()
    return _DRAFTS.pop(draft_id, None)


def _cleanup() -> None:
    now = time.time()
    expired = [k for k, v in _DRAFTS.items() if now - v.created_at > DRAFT_TTL_S]
    for k in expired:
        _DRAFTS.pop(k, None)
