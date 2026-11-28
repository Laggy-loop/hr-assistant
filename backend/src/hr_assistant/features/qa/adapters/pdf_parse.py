"""PDF parser for knowledge-base uploads (v0.2.3-alpha): pypdf text extraction.

Each page with enough text becomes one clause (clause_no = page number), so
citations name the PAGE the rule came from. Extraction quality varies for
Persian PDFs — that is exactly why the upload flow shows the EXTRACTED TEXT
for review (preview → confirm) before anything is registered.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

_MIN_PAGE_CHARS = 30  # skip blank/scanned pages (no OCR in the alpha)

_FILENAME_VERSION_RE = re.compile(r"-v(\d+)\.pdf$", re.IGNORECASE)


def slug_doc_id(stem: str) -> str:
    """Filename stem -> doc id: keep Persian letters/digits, dashes for spaces."""
    stem = stem.strip()
    for ch in " \t_":
        stem = stem.replace(ch, "-")
    stem = re.sub(r"[^\\w\u0600-\u06FF-]", "", stem, flags=re.UNICODE)
    return stem or "pdf-doc"


def parse_pdf(path: str | Path, doc_id: str | None = None) -> tuple[str, list]:
    """Extract per-page text. Returns (doc_id, clauses) where clauses are
    ParsedClause-like objects with clause_no = str(page_number)."""
    from pypdf import PdfReader

    from hr_assistant.features.qa.adapters.docx_parse import ParsedClause

    p = Path(path)
    reader = PdfReader(str(p))
    clauses = []
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if len(text) < _MIN_PAGE_CHARS:
            continue
        clauses.append(ParsedClause(clause_no=str(i), text=text))
    stem = p.stem
    version_match = _FILENAME_VERSION_RE.search(stem.lower())
    base_stem = stem[: version_match.start()] if version_match else stem
    resolved_id = doc_id or slug_doc_id(base_stem)
    return resolved_id, clauses


def default_version_for(path: str | Path) -> str:
    """`report-v2.pdf` -> "v2"; anything else -> "v1"."""
    m = _FILENAME_VERSION_RE.search(Path(path).stem.lower())
    return f"v{m.group(1)}" if m else "v1"


def today_default() -> date:
    from datetime import date as _d

    return _d.today()
