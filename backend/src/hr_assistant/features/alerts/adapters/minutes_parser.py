"""Minutes parser (FR-12, AT-F2-08) — python-docx, Format A (BUILD-SPEC §12).

Format A (the generator's format; real format is TBD — QUESTIONS.md Q17):
  header paragraph(s): title, "تاریخ: YYYY-MM-DD", "حاضران: name، name"
  then one paragraph per statement: "Name: statement text".

Privacy (FR-12): the raw text is DISCARDED after extraction — only the file
hash and per-person contribution counts survive. On an unparseable structure:
fallback to LLM structured extraction (JSON schema + Pydantic validation) over
the pseudonymized roster; if still invalid → reject with a clear error
(no guessing).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from pydantic import BaseModel, Field, ValidationError

_SPEAKER_RE = re.compile(r"^([^:]{1,60}):\s+(.+)$")
_ATTENDEES_RE = re.compile(r"^حاضران:\s*(.+)$")
_DATE_RE = re.compile(r"^تاریخ:\s*(\d{4}-\d{2}-\d{2})$")


@dataclass
class ParsedMinutes:
    meeting_date: date
    # display_name -> contribution count (pid mapping done by the caller via roster)
    counts: dict[str, int] = field(default_factory=dict)
    attendees: list[str] = field(default_factory=list)
    file_hash: str = ""
    parse_mode: str = "format_a"  # format_a | llm_fallback


def file_hash(path: str | Path) -> str:
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return f"sha256:{digest[:16]}"


def parse_minutes_format_a(path: str | Path) -> ParsedMinutes:
    """Parse Format A minutes. Raises ValueError when the structure doesn't match
    (the service layer then tries the LLM fallback)."""
    doc = DocxDocument(str(path))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    if not paragraphs:
        raise ValueError(f"{path}: minutes file has no text")

    meeting_date: date | None = None
    attendees: list[str] = []
    counts: dict[str, int] = {}

    for text in paragraphs:
        m_date = _DATE_RE.match(text)
        if m_date:
            meeting_date = date.fromisoformat(m_date.group(1))
            continue
        m_att = _ATTENDEES_RE.match(text)
        if m_att:
            attendees = [a.strip() for a in m_att.group(1).split("،") if a.strip()]
            continue
        m_speaker = _SPEAKER_RE.match(text)
        if m_speaker:
            speaker = m_speaker.group(1).strip()
            counts[speaker] = counts.get(speaker, 0) + 1

    if meeting_date is None or not counts:
        raise ValueError(f"{path}: not Format A (missing تاریخ header or 'Name: statement' turns)")

    return ParsedMinutes(
        meeting_date=meeting_date,
        counts=counts,
        attendees=attendees,
        file_hash=file_hash(path),
        parse_mode="format_a",
    )


# --- LLM structured-extraction fallback (AT-F2-08) ----------------------------


class _LlmMinutes(BaseModel):
    """Validated shape the fallback LLM must produce."""

    meeting_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    attendees: list[str] = Field(default_factory=list)
    contributions: list[dict]  # [{"speaker": str, "count": int}]

    def to_parsed(self, hash_value: str) -> ParsedMinutes:
        return ParsedMinutes(
            meeting_date=date.fromisoformat(self.meeting_date),
            counts={c["speaker"]: int(c["count"]) for c in self.contributions},
            attendees=list(self.attendees),
            file_hash=hash_value,
            parse_mode="llm_fallback",
        )


MINUTES_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "meeting_date": {"type": "string", "pattern": "^\\d{4}-\\d{2}-\\d{2}$"},
        "attendees": {"type": "array", "items": {"type": "string"}},
        "contributions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "speaker": {"type": "string"},
                    "count": {"type": "integer"},
                },
                "required": ["speaker", "count"],
            },
        },
    },
    "required": ["meeting_date", "contributions"],
}


def parse_minutes_llm_fallback(
    path: str | Path, adapter: Any, roster_names: list[str]
) -> ParsedMinutes:
    """LLM structured extraction over pseudonymized roster placeholders.

    The document text sent to the LLM contains ONLY placeholder tokens
    (P0, P1, ...) — never names (AGENTS.md rule 6). If the reply fails
    Pydantic validation → reject with a clear error (no guessing).
    """
    doc = DocxDocument(str(path))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    if not paragraphs:
        raise ValueError(f"{path}: minutes file has no text")

    # Pseudonymize speakers against the roster BEFORE anything leaves the process.
    placeholder_of = {name: f"P{i}" for i, name in enumerate(sorted(roster_names))}
    redacted_lines: list[str] = []
    for text in paragraphs:
        line = text
        for name, placeholder in placeholder_of.items():
            line = line.replace(name, placeholder)
        redacted_lines.append(line)

    messages = [
        {
            "role": "system",
            "content": (
                "Extract meeting minutes metadata. Speakers are placeholder tokens "
                "(P0, P1, ...). Return ONLY JSON matching the schema: meeting_date "
                "(YYYY-MM-DD), attendees (placeholder list), contributions (per "
                "placeholder statement count)."
            ),
        },
        {"role": "user", "content": "\n".join(redacted_lines)},
    ]
    raw = adapter.chat(messages, schema=MINUTES_SCHEMA)
    from hr_assistant.platform.llm.parsing import parse_structured

    data = parse_structured(raw)
    # Map placeholders back to the pseudonymous roster names (in-process only).
    name_of = {v: k for k, v in placeholder_of.items()}
    for item in data.get("contributions", []):
        item["speaker"] = name_of.get(item["speaker"], item["speaker"])
    data["attendees"] = [name_of.get(a, a) for a in data.get("attendees", [])]

    try:
        parsed = _LlmMinutes(**data).to_parsed(file_hash(path))
    except (ValidationError, KeyError, ValueError) as exc:
        raise ValueError(
            f"{path}: LLM fallback produced an invalid minutes structure — rejecting "
            f"(no guessing): {exc}"
        ) from exc
    return parsed


def parse_minutes(path: str | Path, adapter: Any, roster_names: list[str]) -> ParsedMinutes:
    """Format A first, LLM fallback on structure mismatch (AT-F2-08)."""
    try:
        return parse_minutes_format_a(path)
    except ValueError as format_error:
        try:
            return parse_minutes_llm_fallback(path, adapter, roster_names)
        except ValueError:
            raise ValueError(
                f"{path}: unparseable minutes (Format A: {format_error}; "
                "LLM fallback rejected) — fix the file, do not guess"
            ) from format_error


def counts_to_json(parsed: ParsedMinutes) -> str:
    """Compact, loggable form (hash + counts only — no raw text, FR-12)."""
    return json.dumps(
        {
            "hash": parsed.file_hash,
            "date": parsed.meeting_date.isoformat(),
            "counts": parsed.counts,
            "mode": parsed.parse_mode,
        },
        ensure_ascii=False,
    )
