"""Minutes corpus ingestion (FR-12): parse docx minutes → per-person
contribution SignalEvents. Raw text discarded; only hash + counts persist.
Duplicate files (same hash) are skipped — idempotent ingestion."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Engine

from hr_assistant.features.alerts.adapters.minutes_parser import parse_minutes
from hr_assistant.features.alerts.domain.entities import SignalEvent


def ingest_minutes_corpus(
    minutes_dir: Path,
    engine: Engine,
    adapter: Any,
    people: list[dict],
) -> list[SignalEvent]:
    """Parse every meeting-*.docx in the corpus into participation events.

    `people` is the synthetic roster (people.json): display_name -> pid mapping
    is the alias list (BUILD-SPEC §12). Raises ValueError when a speaker is not
    in the roster — fix the file/roster, never guess.
    """
    pid_of = {p["display_name"]: p["pid"] for p in people}
    roster_names = [p["display_name"] for p in people]

    events: list[SignalEvent] = []
    for path in sorted(Path(minutes_dir).glob("meeting-*.docx")):
        parsed = parse_minutes(path, adapter, roster_names)
        for speaker, count in parsed.counts.items():
            pid = pid_of.get(speaker)
            if pid is None:
                raise ValueError(
                    f"{path}: speaker {speaker!r} not in roster — fix the minutes file "
                    "or the roster mapping (no guessing)"
                )
            events.append(
                SignalEvent(
                    pid=pid,
                    signal="meeting_participation",
                    source="minutes",
                    occurred_at=datetime(
                        parsed.meeting_date.year,
                        parsed.meeting_date.month,
                        parsed.meeting_date.day,
                        tzinfo=UTC,
                    ),
                    value={"contributions": count, "meeting_hash": parsed.file_hash},
                )
            )
    return events
