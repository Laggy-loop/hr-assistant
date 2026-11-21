"""Parser for synthetic policy .docx files (the format produced by the M1 generator).

Structure (generator's `_write_policy_docx`):
  heading/title paragraph, synthetic-notice paragraph,
  metadata paragraphs "شناسه سند: …", "نسخه: vN", "تاریخ اعمال: YYYY-MM-DD",
  then one paragraph per clause: "ماده N. text".

Parsing is isolated here so a real-format policy only needs a new parser
(the minutes equivalent is MinutesParser in backend/signals, M4).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from docx import Document as DocxDocument

_CLAUSE_RE = re.compile(r"^ماده\s+(\d+)\.?\s+(.*)$")
_META_RE = re.compile(r"^(شناسه سند|نسخه|تاریخ اعمال|دسته سند):\s*(.+)$")


@dataclass
class ParsedClause:
    clause_no: str
    text: str


@dataclass
class ParsedPolicyDoc:
    doc_id: str
    title: str
    version: str
    effective_date: date
    category: str = "company_policy"  # company_policy | labor_ministry (v0.2.0)
    clauses: list[ParsedClause] = field(default_factory=list)

    def clause_map(self) -> dict[str, str]:
        return {c.clause_no: c.text for c in self.clauses}


def parse_policy_docx(path: str | Path) -> ParsedPolicyDoc:
    """Parse one policy .docx into id/version/date + clause list.

    Raises ValueError on missing metadata — callers reject unparseable input
    with a clear error instead of guessing (BUILD-SPEC §12 principle).
    """
    doc = DocxDocument(str(path))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    if not paragraphs:
        raise ValueError(f"{path}: document has no text paragraphs")

    title = paragraphs[0]
    doc_id: str | None = None
    version: str | None = None
    effective: date | None = None
    category = "company_policy"
    clauses: list[ParsedClause] = []

    for text in paragraphs:
        meta = _META_RE.match(text)
        if meta:
            key, value = meta.group(1), meta.group(2).strip()
            if key == "شناسه سند":
                doc_id = value
            elif key == "دسته سند":
                category = value
            elif key == "نسخه":
                version = value
            elif key == "تاریخ اعمال":
                effective = date.fromisoformat(value)
            continue
        clause = _CLAUSE_RE.match(text)
        if clause:
            clauses.append(ParsedClause(clause_no=clause.group(1), text=clause.group(2).strip()))

    if not doc_id or not version or effective is None:
        raise ValueError(
            f"{path}: missing metadata (شناسه سند/نسخه/تاریخ اعمال) — cannot ingest without version info"
        )
    if not clauses:
        raise ValueError(f"{path}: no clauses found (expected 'ماده N.' paragraphs)")

    return ParsedPolicyDoc(
        doc_id=doc_id,
        title=title,
        version=version,
        effective_date=effective,
        category=category,
        clauses=clauses,
    )
